import java.io.IOException;
import java.nio.file.Path;
import java.util.List;

/** Small Java command-line companion for the pothole demo's SQLite database. */
public class OfficerConsole {
    private static final List<String> STATUSES = List.of("Pending", "In Progress", "Resolved");

    private static String sql(String value) {
        return "'" + value.replace("'", "''") + "'";
    }

    private static void runSql(Path database, String statement) throws IOException, InterruptedException {
        Process process = new ProcessBuilder("sqlite3", "-header", "-column", database.toString(), statement)
                .inheritIO().start();
        int exit = process.waitFor();
        if (exit != 0) throw new IllegalStateException("sqlite3 exited with status " + exit);
    }

    public static void main(String[] args) throws Exception {
        if (args.length < 1 || args.length > 3) {
            System.err.println("Usage: java OfficerConsole.java [database-file] summary|list|status TRACKING-CODE STATUS");
            System.exit(2);
        }
        Path database = Path.of("data/potholes.db");
        int commandAt = 0;
        if (args.length >= 2 && !List.of("summary", "list", "status").contains(args[0])) {
            database = Path.of(args[0]);
            commandAt = 1;
        }
        String command = args[commandAt];
        switch (command) {
            case "summary" -> runSql(database,
                    "SELECT status, COUNT(*) AS reports FROM reports GROUP BY status ORDER BY status;");
            case "list" -> runSql(database,
                    "SELECT tracking_code, title, location, status, created_at FROM reports ORDER BY created_at DESC;");
            case "status" -> {
                if (args.length - commandAt != 3) throw new IllegalArgumentException("status requires a tracking code and a status");
                String code = args[commandAt + 1];
                String status = args[commandAt + 2];
                if (!code.matches("PTH-[A-Z0-9]{4,12}")) throw new IllegalArgumentException("Invalid tracking code");
                if (!STATUSES.contains(status)) throw new IllegalArgumentException("Status must be Pending, In Progress, or Resolved");
                runSql(database, "UPDATE reports SET status=" + sql(status) + ", updated_at=CURRENT_TIMESTAMP WHERE tracking_code=" + sql(code) + "; SELECT changes() AS updated_rows;");
            }
            default -> throw new IllegalArgumentException("Unknown command: " + command);
        }
    }
}
