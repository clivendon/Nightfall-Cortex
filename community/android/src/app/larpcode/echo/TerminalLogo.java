package app.larpcode.echo;

import android.content.Context;
import android.widget.ImageView;

/** Scale the transparent brand lockup to the available toolbar width. */
final class TerminalLogo extends ImageView {
    TerminalLogo(Context context) {
        super(context);
        setContentDescription("Nightfall Cortex");
        setImageResource(R.drawable.nr_header);
        setScaleType(ScaleType.FIT_START);
    }
}
