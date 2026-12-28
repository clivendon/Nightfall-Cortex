package app.larpcode.echo;

import android.app.Activity;
import android.app.Dialog;
import android.graphics.ImageFormat;
import android.graphics.SurfaceTexture;
import android.hardware.Camera;
import android.view.*;
import android.widget.*;
import com.google.zxing.*;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.function.Consumer;

/** Short-lived rear camera preview. Only the current luminance plane is decoded in memory. */
@SuppressWarnings("deprecation")
final class QrScanner implements TextureView.SurfaceTextureListener {
    private final Activity activity;
    private final Dialog dialog;
    private final Consumer<String> result;
    private final ExecutorService reader = Executors.newSingleThreadExecutor();
    private Camera camera;
    private boolean closed;

    QrScanner(Activity a, Consumer<String> result) {
        this.activity = a;
        this.result = result;
        dialog = new Dialog(a);
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
        dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        LinearLayout body = new LinearLayout(a);
        body.setOrientation(LinearLayout.VERTICAL);
        TextView title = new TextView(a);
        title.setText("Center the QR from your PC");
        title.setGravity(Gravity.CENTER);
        title.setPadding(20,35,20,35);
        title.setTextSize(18);
        body.addView(title);
        TextureView view = new TextureView(a);
        int w = Math.min(a.getResources().getDisplayMetrics().widthPixels * 85 / 100,
                         a.getResources().getDisplayMetrics().heightPixels * 55 / 100);
        body.addView(view, w, w);
        Button cancel = new Button(a);
        cancel.setText("Cancel");
        cancel.setOnClickListener(v -> close());
        body.addView(cancel);
        view.setSurfaceTextureListener(this);
        dialog.setContentView(body);
        dialog.setOnDismissListener(d -> release());
        dialog.show();
    }

    private void release() {
        closed = true;
        reader.shutdownNow();
        Camera old = camera;
        camera = null;
        if (old != null) {
            try { old.stopPreview(); } catch (RuntimeException ignored) {}
            old.release();
        }
    }
    void close() { release(); dialog.dismiss(); }
    private void failed() {
        close();
        Toast.makeText(activity,"Camera unavailable. Use the pairing link instead.",Toast.LENGTH_LONG).show();
    }

    @Override public void onSurfaceTextureAvailable(SurfaceTexture s, int w, int h) {
        if (closed) return;
        try {
            Camera.CameraInfo info = new Camera.CameraInfo();
            int id = 0;
            for (; id < Camera.getNumberOfCameras(); id++) {
                Camera.getCameraInfo(id, info);
                if (info.facing == Camera.CameraInfo.CAMERA_FACING_BACK) break;
            }
            camera = Camera.open(id);
            Camera.Parameters p = camera.getParameters();
            List<String> modes = p.getSupportedFocusModes();
            if (modes.contains(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE))
                p.setFocusMode(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE);
            Camera.Size best = p.getPreviewSize();
            for (Camera.Size size : p.getSupportedPreviewSizes()) {
                if (Math.abs(size.width - 1280) < Math.abs(best.width - 1280)) best = size;
            }
            p.setPreviewSize(best.width,best.height);
            p.setPreviewFormat(ImageFormat.NV21);
            camera.setParameters(p);
            int rotation = activity.getWindowManager().getDefaultDisplay().getRotation() * 90;
            camera.setDisplayOrientation((info.orientation - rotation + 360) % 360);
            camera.setPreviewTexture(s);
            camera.startPreview();
            next();
        } catch (Exception e) { failed(); }
    }

    private void next() {
        if (closed) return;
        try {
            camera.setOneShotPreviewCallback((frame, cam) -> {
                if (closed) return;
                if (frame == null) { failed(); return; }
                Camera.Size sz = cam.getParameters().getPreviewSize();
                reader.execute(() -> {
                    try {
                        PlanarYUVLuminanceSource src = new PlanarYUVLuminanceSource(
                            frame,sz.width,sz.height,0,0,sz.width,sz.height,false);
                        String text = new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(src))).getText();
                        activity.runOnUiThread(() -> {
                            if (!closed) { close(); result.accept(text); }
                        });
                    } catch (ReaderException | RuntimeException e) { activity.runOnUiThread(this::next); }
                });
            });
        } catch (RuntimeException e) { failed(); }
    }
    @Override public boolean onSurfaceTextureDestroyed(SurfaceTexture s) { release(); return true; }
    @Override public void onSurfaceTextureUpdated(SurfaceTexture s) {}
    @Override public void onSurfaceTextureSizeChanged(SurfaceTexture s, int w, int h) {}
}
