package app.larpcode.echo;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.view.View;

/** Terminal wordmark drawn on a pixel grid so it looks the same with any system font. */
final class TerminalLogo extends View {
    private static final String[] SABLE = {" ███  ██  ███  █    ████", "█    █  █ █  █ █    █   ", " ██  ████ ███  █    ███ ", "   █ █  █ █  █ █    █   ", "███  █  █ ███  ████ ████"};
    private static final String[] RELAY = {"███  ████ █     ██  █  █", "█  █ █    █    █  █ █  █", "███  ███  █    ████  ██ ", "█ █  █    █    █  █  ██ ", "█  █ ████ ████ █  █  ██ "};
    private final Paint paint = new Paint();
    TerminalLogo(Context context) {
        super(context);
        setContentDescription("Sable Relay");
    }
    @Override protected void onDraw(Canvas canvas) {
        float w=Math.min(getWidth()/50f,getHeight()/8f);
        float h=w*1.55f,top=(getHeight()-h*5)/2;
        for(int y=0;y<5;y++){
            String row=SABLE[y]+"  "+RELAY[y];
            for(int x=0;x<row.length();x++)if(row.charAt(x)=='█'){
                paint.setColor(x<24?0xffeeeeee:0xffb8a1fe);
                canvas.drawRect(Math.round(x*w),Math.round(top+y*h),Math.round((x+1)*w),Math.round(top+(y+1)*h),paint);
            }
        }
    }
}
