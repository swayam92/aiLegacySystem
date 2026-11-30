public class CsvParser {
    public String[] parseLine(String s) {
        if (s == null || s.trim().isEmpty()) {
            return new String[0];
        }
        String[] parts = s.split(",");
        String[] out = new String[parts.length];
        for (int i = 0; i < parts.length; i++) {
            out[i] = parts[i].trim();
        }
        return out;
    }
}
