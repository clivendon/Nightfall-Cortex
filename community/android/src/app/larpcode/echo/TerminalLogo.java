package app.larpcode.echo;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.view.View;

/** The two foreground grids in packages/tui/src/logo.ts. No block-font fallback on Android. */
final class TerminalLogo extends View {
    private static final String[] LARP = {"█     ██  ███  ███ ", "█    █  █ █  █ █  █", "█    ████ ███  ███ ", "████ █  █ █  █ █   "};
    private static final String[] CODE = {" ███  ██  ███  ████", "█    █  █ █  █ █   ", "█    █  █ █  █ ███ ", " ███  ██  ███  ████"};
    private final Paint paint = new Paint();
    TerminalLogo(Context context) {
        super(context);
        setContentDescription("LarpCode");
    }
    @Override protected void onDraw(Canvas canvas) {
        float w=Math.min(getWidth()/39f,getHeight()/7f);
        float h=w*1.67f,top=(getHeight()-h*4)/2;
        for(int y=0;y<4;y++){
            String row=LARP[y]+" "+CODE[y];
            for(int x=0;x<row.length();x++)if(row.charAt(x)=='█'){
                paint.setColor(x<19?0xff999999:0xffeeeeee);
                canvas.drawRect(Math.round(x*w),Math.round(top+y*h),Math.round((x+1)*w),Math.round(top+(y+1)*h),paint);
            }
        }
    }
}
