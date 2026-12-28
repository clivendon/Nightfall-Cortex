package app.larpcode.echo;

/** Parser checks on a JDK with android.jar. No network or Android runtime needed. */
public final class MarkdownTest {
    private static void check(String input, String expected) {
        String result = Markdown.plain(input);
        if (!expected.equals(result)) throw new AssertionError("Expected <" + expected + ">, got <" + result + ">");
    }
    private static void fenceBoundaries() {
        for (String fence : new String[]{"```", "~~~"}) {
            String start = fence + "text\n";
            String other = fence.equals("~~~") ? "```" : "~~~";
            String literal = "- **literal**\n# still code";
            for (String indent : new String[]{"    ", "\t", "  \t"}) {
                String body = indent + fence + "\n" + literal;
                check(start + body, body);
                check(start + body + "\n" + fence + "\n- done", body + "\n• done");
            }
            String longer = fence + fence.charAt(0);
            check(start + "   " + longer + " \t\n- done", "• done");
            check(longer + "\n" + fence + "\n" + literal, fence + "\n" + literal);
            check(start + other + "\n" + literal, other + "\n" + literal);
            check(start + fence + other + "\n" + literal, fence + other + "\n" + literal);
        }
    }
    public static void main(String[] args) {
        fenceBoundaries();
        // A tilde fence can contain backticks in its info string, even mid-stream.
        String longFence = new String(new char[16000]).replace('\0', '~');
        String opening = longFence + "lang `example`\n";
        String literal = "- **literal**\n# still code";
        check("~~~lang `example`\n" + literal, literal);
        check(opening + literal + "\n" + longFence + "\n- done", literal + "\n• done");
        check("```lang `example`\n- done", "```lang example\n• done");
        check("# **Header**\n\n- **bold**\n* `file.txt`\n2. done","Header\n\n• bold\n• file.txt\n2. done");
        check("### Try\r\n```sh\n  echo **a**\n# title\n```\nDone","Try\n  echo **a**\n# title\nDone");
        check("~~~\n**unfinished**","**unfinished**");
        check("`a_b/c` C:\\app\\__init__.py /app/__init__.py /one_two_three /x/*.zip", "a_b/c C:\\app\\__init__.py /app/__init__.py /one_two_three /x/*.zip");
        check("[guide](https://example.org/a_(1))", "guide https://example.org/a_(1)");
        check("![test](file:///private/path)", "test file:///private/path");
        check("<script>alert(1)</script> **partial", "<script>alert(1)</script> **partial");
        check("| File | State |\n|:---|---:|\n| `/a_b/c` | **ok** |\n| `x|y` | wait |",
              "File  /a_b/c\nState  ok\n\nFile  x|y\nState  wait");
        check("a | b\n---\nx | y", "a | b\n────────\nx | y");
        check("1. `a**b`\n   - next", "1. a**b\n   • next");
    }
}
