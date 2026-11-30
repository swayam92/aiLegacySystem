public class OrderTotal {
    public double compute(double a, int n, boolean v) {
        double s = a * n;
        double f = 0;

        if (v && s > 500) {
            f = s * 0.15;
        } else if (s > 500) {
            f = s * 0.05;
        }

        return s - f;
    }
}
