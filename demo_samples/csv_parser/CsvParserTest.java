import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.assertArrayEquals;

public class CsvParserTest {
    private final CsvParser parser = new CsvParser();

    @Test
    void testParsesAndTrimsFields() {
        assertArrayEquals(new String[]{"alpha", "beta", "gamma"}, parser.parseLine(" alpha , beta , gamma "));
    }

    @Test
    void testBlankInputReturnsEmptyArray() {
        assertArrayEquals(new String[0], parser.parseLine("   "));
    }

    @Test
    void testNullInputReturnsEmptyArray() {
        assertArrayEquals(new String[0], parser.parseLine(null));
    }
}
