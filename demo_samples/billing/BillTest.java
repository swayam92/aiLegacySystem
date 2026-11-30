import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.assertEquals;

public class BillTest {
    private final Bill bill = new Bill();

    @Test
    void testTotalBelowThresholdGetsNoDiscount() {
        assertEquals(900.0, bill.calculate(100.0, 9), 0.001);
    }

    @Test
    void testTotalEqualToThresholdGetsNoDiscount() {
        assertEquals(1000.0, bill.calculate(100.0, 10), 0.001);
    }

    @Test
    void testTotalAboveThresholdGetsTenPercentDiscount() {
        assertEquals(1080.0, bill.calculate(120.0, 10), 0.001);
    }

    @Test
    void testZeroQuantityReturnsZero() {
        assertEquals(0.0, bill.calculate(250.0, 0), 0.001);
    }
}
