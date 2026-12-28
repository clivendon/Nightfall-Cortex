package app.larpcode.echo;

public final class BriefTest {
    private static void check(boolean ok) { if (!ok) throw new AssertionError(); }
    public static void main(String[] args) {
        String shortText = "# Build\n**The build passed.**";
        check(Brief.overview(shortText).equals("The build passed."));
        check(!Brief.longReply(shortText));
        check(Brief.overview("The RTX 5080 is idle.").equals("The RTX 5080 is idle."));
        check(Brief.detail("msg-temp-32\nrunTest()\nEverything works.").equals("Everything works."));
        String longText = "The phone reconnects after the PC comes back online. "
                + "I checked the pairing flow and tested it twice. The same chat stays open after a restart. "
                + "If the phone is offline, it keeps your draft until you reconnect.";
        check(Brief.longReply(longText));
        check(Brief.overview(longText).startsWith("The phone reconnects"));
        check(Brief.overview(longText).endsWith("?"));
        check(Brief.detail(longText).equals(longText));
        String privateText = "The tests passed.\n```sh\necho secret\n```\n[Notes](https://example.org/private)\n"
                + "/home/private/file\nPIN: 1234\nYour password is:\nhunter2\nses_mock1\nC:\\Docs\\secret\n"
                + "Call me at 555-0101\n`echo test`\n~~~py\nThis should not be spoken.";
        check(Brief.detail(privateText).equals("The tests passed."));
        check(!Brief.longReply(privateText));
        for (String s:new String[]{"No, thanks!", "I'm all set.", "Thank you", "That’s all I needed.", "We're good.",
                "No thanks, man!", "Thanks, Sable.", "That's it for now.", "I'm all set, thanks.",
                "All set.", "We're done.", "No, I'm good, thank you.", "That's all for now."})
            check(Brief.follow(s)==-1);
        for (String s:new String[]{"Tell me more", "Yeah, go ahead.", "Can you explain that?", "More details please", "Yes!", "Yes, please.", "Sure, tell me more."})
            check(Brief.follow(s)==1);
        for (String s:new String[]{"approve", "yes run that", "thanks but send it", "stop the PC", "tell me more about cars",
                "Thanks Sable, check my memory", "We're done when the tests pass", "No thanks, keep looking",
                "That's it for now, send it", "Thanks for the update on my GPU", "All set for tomorrow?"})
            check(Brief.follow(s)==0);
    }
}
