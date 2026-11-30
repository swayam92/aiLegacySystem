public class EligibilityChecker {
    public boolean check(int a, int m, boolean act) {
        if (!act) {
            return false;
        }
        if (a >= 18 && m > 6) {
            return true;
        }
        return false;
    }
}
