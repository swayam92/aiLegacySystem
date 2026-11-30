public class ShippingCalculator {
    public double calc(double w, boolean exp) {
        if (w <= 0) {
            return 0;
        }
        double base = 50.0;
        if (w > 5.0) {
            base = base + (w - 5.0) * 10.0;
        }
        if (exp) {
            base = base + 25.0;
        }
        return base;
    }
}
