import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.assertEquals;

public class ShippingCalculatorTest {
    private final ShippingCalculator calc = new ShippingCalculator();

    @Test
    void testZeroWeightCostsZero() {
        assertEquals(0.0, calc.calc(0.0, true), 0.001);
    }

    @Test
    void testAtFiveKgStandardCostsBaseRate() {
        assertEquals(50.0, calc.calc(5.0, false), 0.001);
    }

    @Test
    void testAboveFiveKgExpressAddsSurchargeAndExpressFee() {
        assertEquals(95.0, calc.calc(7.0, true), 0.001);
    }
}
