package app.larpcode.echo;

import java.util.Locale;
import java.util.regex.Pattern;

/** Offline, extractive readback. Never treat a follow-up as an approval or new chat command. */
final class Brief {
    private static final String PRIVATE = "Please check the reply in chat.";
    private static final String[] OFFERS = {
        "Want the details?", "Should I go into more detail?", "Want to hear more?"
    };
    private static final Pattern FENCE = Pattern.compile("^\\s*(?:```|~~~).*");
    private static final Pattern SENSITIVE = Pattern.compile(
        "(?i)\\b(?:passwords?|credentials?|secret|passphrase|auth(?:orization)?|bearer|cookie|email|"
        + "account number|recovery|bank|private key|seed phrase|api[ _-]?key|access key|token|"
        + "sign[ -]?in code|verification|confirmation|one[ -]?time|passcode|pin|otp|"
        + "phone number|address|social security|card number|id|uuid|sessionid|requestid|"
        + "your code|code is|key is|username|ssh|login)\\b");
    private static final Pattern TECHNICAL = Pattern.compile(
        "[`<>@{}$|=\\\\/_~#\\[\\]\\p{Cc}\\p{Cf}]|(?:\\d[ .-]?){5}|\\b[0-9a-fA-F]{7,}\\b|"
        + "[A-Za-z0-9-]{22,}|\\b[A-Za-z0-9]+\\.[A-Za-z]{2,}\\b|"
        + "\\b(?:[a-zA-Z]+-?\\d+){2,}\\b|\\b\\d{4}\\b(?!\\s*(?:[Ff][Pp][Ss]|[Hh][Zz]|[Mm][Hh][Zz]))|"
        + "(?i)\\b(?:sudo|curl|chmod|wget|powershell|python3?|npm|echo -n|systemctl|rm -rf|git (?:add|push|commit))\\b");
    private static final Pattern STOP = Pattern.compile(
        "(?:no|nope|nah|no more details?(?: thanks| thank you)?|(?:no )?(?:thanks|thank you)(?: man| (?:nightfall|sable)| very much)?|"
        + "no im good thanks (?:nightfall|sable)|no thanks im good|no thanks im good (?:nightfall|sable)|"
        + "thats (?:it|all)(?: for now)?|thats all i needed|all good|we re good|were good|were done|"
        + "(?:(?:no )?im good|(?:im )?all set)(?: thanks| thank you)?|"
        + "appreciate it|thatll do|stop|stop talking|stop reading|never mind|nevermind|cancel|got it)");
    private static final Pattern MORE = Pattern.compile(
        "(?:(?:yes|yeah|yep|sure|okay|ok|please) )?(?:(?:could you|can you|would you) )?"
        + "(?:yes|yeah|yep|sure|go ahead|keep going|continue|more|more details?|details?|the details|"
        + "tell me more(?: about (?:that|it))?|say more|expand on that|explain(?: that| it)?(?: more| further)?|"
        + "go into (?:more )?details?|give me (?:the |more |the full )?details?|"
        + "read (?:the rest|more|it all|it out|the details|the full (?:reply|answer|response)))");

    static int follow(String input) {
        if (input == null || input.length() > 160) return 0;
        String line = input.toLowerCase(Locale.US).replace("’","").replace("'","")
                .replaceAll("[,.!?]+", " ").trim().replaceAll("\\s+", " ").replaceFirst(" please$", "");
        if (STOP.matcher(line).matches()) return -1;
        return MORE.matcher(line).matches() ? 1 : 0;
    }

    static String overview(String text) {
        String safe = detail(text);
        if (safe.length() <= 180) return safe;
        String point = first(safe);
        if (point.isEmpty()) return PRIVATE;
        if (point.equals(safe)) return point;
        return point + " " + OFFERS[(safe.hashCode() & Integer.MAX_VALUE) % OFFERS.length];
    }

    static boolean longReply(String text) {
        String safe = detail(text);
        if (safe.length() <= 180) return false;
        String point = first(safe);
        return !point.isEmpty() && point.length() < safe.length();
    }

    private static String first(String safe) {
        int end = 0;
        for (int i = 0; i < safe.length() && i < 205; i++) {
            if (".?!".indexOf(safe.charAt(i)) >= 0 && (i+1 == safe.length() || safe.charAt(i+1) == ' ')) {
                end = i+1;
                if (end >= 30) break;
            }
        }
        return safe.substring(0,end);
    }

    static String detail(String text) {
        if (text == null || text.isEmpty()) return PRIVATE;
        StringBuilder result = new StringBuilder();
        String fence = null;
        boolean skipValue = false;
        // Preserve complete statements. Skip unsafe sentences rather than replacing parts of a command.
        for (String raw : text.replace('\r', '\n').split("\n", 1200)) {
            String line = raw.trim();
            if (fence != null) {
                if (line.startsWith(fence) && line.substring(fence.length()).trim().isEmpty()) fence=null;
                continue;
            }
            if (FENCE.matcher(raw).matches()) {
                int n=3;
                while (n<line.length() && line.charAt(n)==line.charAt(0)) n++;
                fence=line.substring(0,n);
                continue;
            }
            if (line.isEmpty()) continue;
            if (skipValue) { skipValue=false; continue; }
            if (line.startsWith("-----BEGIN ") || line.toLowerCase(Locale.US).contains("<pre")
                    || line.toLowerCase(Locale.US).contains("<code")) break;
            if (line.length()>2048 || raw.startsWith("    ") || raw.startsWith("\t") || line.startsWith(">")
                    || line.startsWith("#") || line.contains("|") || line.contains("`")) continue;
            line = line.replaceFirst("^(?:[-+*]|[0-9]{1,2}[.)])\\s+", "");
            for (String part : line.split("(?<=[.!?])\\s+")) {
                String sentence = Markdown.plain(part).trim().replaceAll("\\s+", " ");
                if (SENSITIVE.matcher(sentence).find()) {
                    skipValue = sentence.endsWith(":") || sentence.endsWith("=");
                    continue;
                }
                String inspect = sentence.replaceAll("(?i)\\b(?:RTX|GTX|RX) *[0-9]{4}\\b", "GPU");
                if (sentence.length()<2 || sentence.length()>320 || TECHNICAL.matcher(inspect).find()
                        || sentence.matches("(?i).*(?:\\b(?:msg|ses|per|req)-[a-z0-9-]+|\\b[0-9a-f]{8}-[0-9a-f-]+|\\w+\\(.*\\)).*")
                        || sentence.endsWith(":") || sentence.matches("[-*=• ]+")) continue;
                if (result.length()+sentence.length()>1050) return result.toString();
                if (result.length()>0) result.append(' ');
                result.append(sentence);
                if (".!?".indexOf(sentence.charAt(sentence.length()-1))<0) result.append('.');
            }
        }
        return result.length()==0 ? PRIVATE : result.toString();
    }

    private Brief() {}
}
