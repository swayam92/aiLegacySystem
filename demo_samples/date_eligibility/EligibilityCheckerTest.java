import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

public class EligibilityCheckerTest {
    private final EligibilityChecker checker = new EligibilityChecker();

    @Test
    void testInactiveUserIsNotEligible() {
        assertFalse(checker.check(25, 12, false));
    }

    @Test
    void testSixMonthsExactIsNotEligible() {
        assertFalse(checker.check(18, 6, true));
    }

    @Test
    void testAdultWithSevenMonthsActiveIsEligible() {
        assertTrue(checker.check(18, 7, true));
    }
}
