import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.assertEquals;

public class OrderTotalTest {
    private final OrderTotal orderTotal = new OrderTotal();

    @Test
    void testBelowThresholdStandard() {
        assertEquals(400.0, orderTotal.compute(100.0, 4, false), 0.001);
    }

    @Test
    void testAtThresholdGetsNoDiscount() {
        assertEquals(500.0, orderTotal.compute(100.0, 5, true), 0.001);
    }

    @Test
    void testAboveThresholdStandardGetsFivePercent() {
        assertEquals(570.0, orderTotal.compute(100.0, 6, false), 0.001);
    }

    @Test
    void testAboveThresholdVipGetsFifteenPercent() {
        assertEquals(510.0, orderTotal.compute(100.0, 6, true), 0.001);
    }
}
