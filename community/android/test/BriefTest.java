package app.larpcode.echo;

public final class BriefTest {
    private static void check(boolean ok) { if (!ok) throw new AssertionError(); }

    private static void readbackBoundaries() {
        String first = "The weather today is warm and mild.";
        String start = first + " The sky is clear over the hills. A gentle breeze moves through the tall trees, "
                + "and the old path winds along the river to a meadow full of ";
        String at180 = start + "birds.";
        String at181 = start + "swifts.";
        check(at180.length() == 180 && at181.length() == 181);
        check(Brief.detail(at180).equals(at180) && Brief.detail(at181).equals(at181));
        check(!Brief.longReply(at180));
        check(Brief.overview(at180).equals(at180));
        check(Brief.longReply(at181));
        String offer = Brief.overview(at181);
        check(offer.startsWith(first + " ") && offer.endsWith("?"));

        // Only the part that can be spoken counts toward the cutoff.
        String filtered = "The secret garden is in bloom. " + at180;
        check(Brief.detail(filtered).equals(at180));
        check(!Brief.longReply(filtered));
        check(Brief.overview(filtered).equals(at180));

        String scene = "A gentle breeze moves through the trees beside the river, carrying the scent of pine "
                + "across the water as the afternoon sun begins to set behind the hills and the last birds of the day head home";
        String at205 = scene + " to a field.";
        String at206 = scene + " to a meadow.";
        check(at205.length() == 205 && at206.length() == 206);
        check(Brief.detail(at205).equals(at205) && Brief.detail(at206).equals(at206));
        check(Brief.overview(at205).equals(at205));
        check(!Brief.longReply(at205));
        check(Brief.longReply(at205 + " Rain follows."));
        check(Brief.overview(at206).equals(Brief.overview("")));
        check(!Brief.longReply(at206 + " Rain follows."));

        String bay = scene + " while a little fishing boat glides past the old stone bridge "
                + "and disappears into the mist over the quiet bay";
        String at320 = bay + " next to the pier.";
        String at321 = bay + " next to the shore.";
        check(at320.length() == 320 && at321.length() == 321);
        check(Brief.detail(at320).equals(at320));
        check(Brief.detail(at321 + " Rain follows.").equals("Rain follows."));
    }

    public static void main(String[] args) {
        readbackBoundaries();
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
        for (String s:new String[]{"All good.", "No thanks, I’m good Nightfall.", "No, I’m good, thanks Nightfall!", "No thanks, I’m good.", "No more details, thanks.", "No more detail", "No more details, please.", "No, thanks!", "I'm all set.", "Thank you", "That’s all I needed.", "We're good.",
                "No thanks, man!", "Thanks, Nightfall.", "That's it for now.", "I'm all set, thanks.",
                "All set.", "We're done.", "No, I'm good, thank you.", "That's all for now."})
            check(Brief.follow(s)==-1);
        for (String s:new String[]{"Tell me more", "Yeah, go ahead.", "Can you explain that?", "More details please", "Yes!", "Yes, please.", "Sure, tell me more."})
            check(Brief.follow(s)==1);
        for (String s:new String[]{"No thanks, delete files", "No more details, send it", "No more details about the project", "approve", "yes run that", "thanks but send it", "stop the PC", "tell me more about cars",
                "Thanks Nightfall, check my memory", "We're done when the tests pass", "No thanks, keep looking",
                "That's it for now, send it", "Thanks for the update on my GPU", "All set for tomorrow?"})
            check(Brief.follow(s)==0);
    }
}
