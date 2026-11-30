public class Bill {
    public double calculate(double p, int q) {
        double t = p * q;
        double d = 0;

        if (t > 1000) {
            d = t * 0.10;
        }

        return t - d;
    }
}
