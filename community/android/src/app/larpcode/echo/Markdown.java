package app.larpcode.echo;

import android.graphics.Paint;
import android.graphics.Typeface;
import android.text.SpannableString;
import android.text.Spanned;
import android.text.style.LineHeightSpan;
import android.text.style.BackgroundColorSpan;
import android.text.style.ForegroundColorSpan;
import android.text.style.RelativeSizeSpan;
import android.text.style.StyleSpan;
import android.text.style.TypefaceSpan;

import java.util.ArrayList;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** A small text-only Markdown renderer. No HTML, URLSpan, network or intent handling. */
final class Markdown {
    private static final Pattern HEADING = Pattern.compile("^ {0,3}(#{1,6})[ \\t]+");
    private static final Pattern BULLET = Pattern.compile("^(\\s*)[-+*][ \\t]+");
    // Consume the entire run once. Only backtick fences restrict the info string.
    private static final Pattern BLOCK = Pattern.compile("^ {0,3}(?:(```++)[^`]*+|(~~~++)(?s:.*+))$");
    private static final Pattern CELL_RULE = Pattern.compile(":?-{3,}:?");
    private static final int MAX_MARKS = 1200;
    private static final int ACCENT = 0xff36f575, CODE = 0xffa6e7b2, LINK = 0xff91caff;
    private final StringBuilder out = new StringBuilder();
    private final List<Mark> marks = new ArrayList<>();

    private enum Kind { HEADING, BOLD, ITALIC, CODE, LINK, MUTED }

    // Add breathing room above each block, never between wrapped lines of a paragraph or code.
    private static final class SpaceAbove implements LineHeightSpan {
        final int first;
        final float em;
        SpaceAbove(int first, float em) { this.first = first; this.em = em; }
        @Override public void chooseHeight(CharSequence text, int start, int end, int spanStart, int top,
                                            Paint.FontMetricsInt fm) {
            if (start != first) return;
            int extra = Math.round((fm.descent - fm.ascent) * em);
            fm.ascent -= extra;
            fm.top -= extra;
        }
    }

    private static void spacing(SpannableString styled, List<Mark> marks) {
        int first = 0, pos = 0, count = 0;
        String text = styled.toString();
        while (first < text.length() && count++ < MAX_MARKS) {
            int end = text.indexOf('\n', first);
            if (end < 0) end = text.length();
            while (pos < marks.size() && marks.get(pos).end <= first) pos++;
            boolean heading = false, code = false;
            for (int i=pos; i<marks.size() && marks.get(i).end <= end; i++) {
                Mark mark = marks.get(i);
                heading |= mark.kind == Kind.HEADING;
                code |= mark.kind == Kind.CODE && mark.start == first && mark.end == end;
            }
            if (end > first && first > 0) {
                boolean paragraph = first > 1 && text.charAt(first-2) == '\n';
                boolean bullet = text.substring(first,end).trim().startsWith("• ");
                float extra = bullet ? 0.24f : heading ? 0.52f : paragraph ? 0.18f : code ? 0f : 0.12f;
                if (extra > 0f) styled.setSpan(new SpaceAbove(first, extra), first, end, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
            }
            first = end + 1;
        }
    }
    private static final class Mark {
        final Kind kind;
        final int start, end;
        Mark(Kind kind, int start, int end) { this.kind=kind; this.start=start; this.end=end; }
    }

    static CharSequence render(String text) {
        Markdown doc = parse(text);
        SpannableString styled = new SpannableString(doc.out.toString());
        for (Mark m : doc.marks) {
            switch (m.kind) {
                case HEADING:
                    span(styled, m, new RelativeSizeSpan(1.16f));
                    span(styled, m, new ForegroundColorSpan(ACCENT));
                    span(styled, m, new StyleSpan(Typeface.BOLD));
                    break;
                case BOLD:
                    span(styled, m, new StyleSpan(Typeface.BOLD));
                    span(styled, m, new ForegroundColorSpan(0xffb4ffcc));
                    break;
                case ITALIC: span(styled, m, new StyleSpan(Typeface.ITALIC)); break;
                case CODE:
                    span(styled, m, new TypefaceSpan("monospace"));
                    span(styled, m, new BackgroundColorSpan(0xff19241d));
                    span(styled, m, new ForegroundColorSpan(CODE));
                    span(styled, m, new RelativeSizeSpan(0.94f));
                    break;
                case LINK: span(styled, m, new ForegroundColorSpan(LINK)); break;
                case MUTED: span(styled, m, new ForegroundColorSpan(0xffb6bac3)); break;
            }
        }
        if (styled.length() <= 96000) spacing(styled, doc.marks);
        return styled;
    }

    static String plain(String text) { return parse(text).out.toString(); }

    private static void span(SpannableString styled, Mark m, Object style) {
        styled.setSpan(style, m.start, m.end, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
    }

    private void mark(Kind kind, int start) {
        if (out.length() > start && marks.size() < MAX_MARKS) marks.add(new Mark(kind, start, out.length()));
    }

    private void append(String text, Kind kind) {
        int start = out.length();
        out.append(text);
        mark(kind, start);
    }

    private static Markdown parse(String input) {
        Markdown doc = new Markdown();
        if (input == null || input.isEmpty()) return doc;
        if (input.length() > 96000) {
            doc.out.append(input);
            return doc;
        }
        String[] lines = input.replace("\r\n", "\n").replace('\r', '\n').split("\n", -1);
        String fence = null;
        boolean newline = false;
        for (int i = 0; i < lines.length; i++) {
            String line = lines[i];
            if (fence != null) {
                if (repeated(line, fence)) {
                    fence = null;
                    continue;
                }
            } else {
                Matcher block = BLOCK.matcher(line);
                if (block.matches()) {
                    fence = block.group(1) != null ? block.group(1) : block.group(2);
                    continue;
                }
            }
            if (newline) doc.out.append('\n');
            newline = true;
            if (fence != null) doc.append(line, Kind.CODE);
            else if (i + 2 < lines.length && line.contains("|") && lines[i+1].contains("---") && lines[i+1].contains("|"))
                i = doc.table(lines, i);
            else doc.line(line);
        }
        return doc;
    }

    // A closing fence may be longer, but like an opener it allows at most three leading spaces.
    private static boolean repeated(String line, String fence) {
        int i = 0;
        while (i < 3 && i < line.length() && line.charAt(i) == ' ') i++;
        if (!line.startsWith(fence, i)) return false;
        i += fence.length();
        while (i < line.length() && line.charAt(i) == fence.charAt(0)) i++;
        while (i < line.length() && (line.charAt(i) == ' ' || line.charAt(i) == '\t')) i++;
        return i == line.length();
    }

    private void line(String line) {
        Matcher heading = HEADING.matcher(line);
        Matcher bullet = BULLET.matcher(line);
        if (heading.find()) {
            int start = out.length();
            inline(line.substring(heading.end()));
            mark(Kind.HEADING, start);
        } else if (bullet.find()) {
            out.append(bullet.group(1));
            append("• ", Kind.HEADING);
            inline(line.substring(bullet.end()));
        } else if (line.startsWith("> ")) {
            append("│ ", Kind.MUTED);
            inline(line.substring(2));
        } else if (line.startsWith("    ") || line.startsWith("\t")) append(line, Kind.CODE);
        else if (line.equals("---") || line.equals("***")) append("────────", Kind.MUTED);
        else inline(line);
    }

    private static boolean pathChar(char c) {
        return Character.isLetterOrDigit(c) || c=='_' || c=='/' || c=='\\' || c=='.' || c=='-';
    }

    private void inline(String s) {
        if (s.length() > 8192 || marks.size() >= MAX_MARKS) { out.append(s); return; }
        for (int i=0; i<s.length();) {
            char c=s.charAt(i);
            if (c=='[' || (c=='!' && s.startsWith("![",i))) {
                int open = c=='!' ? i+1 : i;
                int labelEnd=s.indexOf("](",open+1);
                if (labelEnd>=0 && s.indexOf(']',open+1)==labelEnd) {
                    int end=linkEnd(s,labelEnd+2);
                    if (end>labelEnd+2) {
                        String label=s.substring(open+1,labelEnd), url=s.substring(labelEnd+2,end);
                        if (!label.isEmpty() && !label.equals(url)) append(label + " ", Kind.BOLD);
                        append(url,Kind.LINK);
                        i=end+1;
                        continue;
                    }
                }
            }
            if (c=='`' || c=='*' || c=='_') {
                int n=1;
                while (i+n<s.length() && s.charAt(i+n)==c) n++;
                boolean code=c=='`';
                if (code || (n<=2 && (i==0 || !pathChar(s.charAt(i-1))))) {
                    int end=s.indexOf(s.substring(i,i+n),i+n);
                    if (end>i+n && (code || (!Character.isWhitespace(s.charAt(i+n))
                            && !Character.isWhitespace(s.charAt(end-1))
                            && (end+n==s.length() || c=='*' || !pathChar(s.charAt(end+n)))))) {
                        append(s.substring(i+n,end),code ? Kind.CODE : n==2 ? Kind.BOLD : Kind.ITALIC);
                        i=end+n;
                        continue;
                    }
                }
                out.append(s,i,i+n);
                i+=n;
            } else { out.append(c); i++; }
        }
    }

    private static int linkEnd(String value, int start) {
        int level=1;
        for (int i=start; i<value.length(); i++) {
            char c=value.charAt(i);
            if (c=='(') level++;
            if (c==')' && --level==0) return i;
        }
        return -1;
    }

    // Stack each row by column name so a narrow screen can wrap long paths independently.
    private int table(String[] lines, int first) {
        List<String> headers=cells(lines[first]), rules=cells(lines[first+1]);
        boolean valid=headers.size()>=2 && headers.size()==rules.size() && headers.size()<=12 && lines[first].length()<300;
        for (String rule:rules) valid &= CELL_RULE.matcher(rule).matches();
        int last=first;
        for (int i=first+2; valid && i<lines.length && i<first+102 && lines[i].contains("|"); i++) {
            List<String> values=cells(lines[i]);
            if (values.size()!=headers.size()) break;
            if (last!=first) out.append("\n\n");
            for (int j=0; j<values.size(); j++) {
                if (j>0) out.append('\n');
                int start=out.length();
                inline(headers.get(j));
                mark(Kind.BOLD,start);
                out.append("  ");
                inline(values.get(j));
            }
            last=i;
        }
        if (last==first) line(lines[first]);
        return last;
    }

    private static List<String> cells(String value) {
        String line=value.trim();
        List<String> parts=new ArrayList<>();
        StringBuilder cell=new StringBuilder();
        boolean code=false;
        for (int i=line.startsWith("|")?1:0; i<line.length(); i++) {
            char c=line.charAt(i);
            if (c=='`') code=!code;
            if (c=='\\' && i+1<line.length() && line.charAt(i+1)=='|') { cell.append('|'); i++; }
            else if (c=='|' && !code) { parts.add(cell.toString().trim()); cell.setLength(0); }
            else cell.append(c);
        }
        if (cell.length()>0 || !line.endsWith("|")) parts.add(cell.toString().trim());
        return parts;
    }
}
