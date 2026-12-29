package app.larpcode.echo;

/** A missing reading leaves a gap at the same position across all charts. */
final class SpeedSeries {
    final double[] samples;
    final double mean, peak;
    final int count;

    SpeedSeries(double... values) {
        samples = values.clone();
        double sum = 0, max = 0;
        int n = 0;
        for (double v : samples) {
            if (!Double.isFinite(v) || v < 0) continue;
            max = Math.max(max, v);
            sum += v;
            n++;
        }
        count = n;
        mean = n == 0 ? Double.NaN : sum / n;
        peak = max;
    }
}
