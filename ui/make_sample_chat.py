"""Write a fictional chat export (ChatGPT conversations.json shape) for the analyzer's sample button.
Facts are mentioned early in each conversation and asked about much later, with filler in between,
like real long chats. Everything here is invented."""
import json
import os
import random

rng = random.Random(11)

FILLER = [
    ("How do I reverse a list in Python?", "Use `items.reverse()` to reverse in place, or `items[::-1]` to get a reversed copy. For large lists the in-place version avoids an extra allocation. If you only need to iterate backwards, `reversed(items)` returns an iterator and copies nothing."),
    ("What's a good way to structure a weekly meal plan?", "Pick two or three base recipes you can cook in bulk, then vary sides and sauces through the week. Plan leftovers on purpose: Sunday's roast becomes Tuesday's wraps. Keep one flexible night for whatever needs using up, and write the shopping list from the plan, not from memory."),
    ("Explain the difference between TCP and UDP briefly.", "TCP gives you a reliable, ordered byte stream with retransmission and congestion control; it costs a handshake and some latency. UDP sends independent datagrams with no delivery guarantee, which suits games, voice and DNS where late data is useless anyway."),
    ("Any tips for writing clearer emails?", "Put the ask in the first two lines, then the context. One topic per email. Use the subject line as a summary, for example 'Decision needed by Friday: vendor choice'. Cut hedging words, and end with the next step and who owns it."),
    ("How long should I rest bread dough?", "For a basic yeasted loaf, the first rise usually takes 1 to 2 hours at room temperature, until roughly doubled. After shaping, a second proof of 45 to 60 minutes is typical. A cold overnight rise in the fridge gives more flavour."),
    ("What does `git rebase -i` do?", "It opens an editor listing your recent commits so you can reorder, squash, edit or drop them before they are replayed onto the new base. It rewrites history, so avoid it on branches other people have already pulled."),
    ("How do I stay focused when working from home?", "Keep a fixed start ritual, work in 50-minute blocks with real breaks, and keep your phone in another room. A written plan for the day with three priorities beats a long to-do list. Close chat apps during deep-work blocks."),
    ("Is it worth learning SQL window functions?", "Yes. Window functions such as ROW_NUMBER, LAG and running SUMs replace many self-joins and subqueries, and they make reports on rankings, gaps and moving averages short and fast."),
    ("What should I pack for a weekend hiking trip?", "Layers rather than one heavy jacket, a waterproof shell, two litres of water, snacks with salt, a headlamp, a basic first-aid kit, a map that works offline, and broken-in boots. Check the forecast the night before and tell someone your route."),
    ("Summarise what a CDN does.", "A content delivery network keeps copies of your static files on servers close to users, so pages load faster and your origin server handles less traffic. Most also absorb traffic spikes and some attacks."),
]

CONVS = [
    {
        "title": "Home server and backups",
        "facts": [
            ("I'm setting up a home server. It's an Intel NUC with 32 GB RAM running Proxmox 8.1, and the NAS is a Synology DS923+ at 192.168.1.40.",
             "Nice setup. Proxmox 8.1 on a NUC with 32 GB is plenty for a few VMs and containers, and the DS923+ is a good backup target. Give both static addresses so backups don't break when the router reassigns IPs."),
            ("Backups should run nightly at 02:30 and keep 14 daily copies. The share is called vault-backups.",
             "Got it: a nightly job at 02:30 to the vault-backups share with 14 dailies retained. Use Proxmox's built-in backup scheduler with the NFS or SMB storage pointed at the NAS."),
        ],
        "questions": [
            ("Remind me, what IP is my NAS on and what's the share name? I need it for the new VM.",
             "Your Synology DS923+ is at 192.168.1.40, and the backup share is vault-backups. Mount it on the new VM the same way as the others."),
            ("I want to change the backup schedule. What time does it run now and how many copies does it keep?",
             "It currently runs nightly at 02:30 and keeps 14 daily copies on vault-backups. If you move it, keep it outside the NAS's own maintenance window."),
            ("Will a 7B model run on my server for local AI?",
             "On the NUC with 32 GB RAM, a quantised 7B model runs fine on CPU in a Proxmox 8.1 LXC container or VM; expect a few tokens per second. Give the guest at least 12 GB."),
        ],
    },
    {
        "title": "Trip to Lisbon",
        "facts": [
            ("We're going to Lisbon from 14 to 19 May. The hotel is Casa Alfama Azul on Rua dos Remédios, and our flight lands at 09:40 on TP1351.",
             "Lovely. With TP1351 landing at 09:40 you'll have most of the first day. Casa Alfama Azul is in Alfama, so you're close to the castle and the viewpoints; bags can usually be left at reception before check-in."),
            ("My partner is vegetarian and allergic to cashews, so restaurants need to handle that.",
             "Noted: vegetarian and a cashew allergy. Portuguese menus lean on fish and meat, so look for places that list vegetarian dishes clearly and mention the allergy when booking."),
        ],
        "questions": [
            ("What time do we land again, and what's the flight number?",
             "Your flight TP1351 lands at 09:40 on 14 May. From the airport the metro or a taxi gets you to Alfama in about 30 minutes."),
            ("Can you suggest a dinner place for our last night?",
             "For 19 May, pick somewhere near Casa Alfama Azul that marks vegetarian dishes clearly, and tell them about the cashew allergy when you book, since some sauces and desserts use cashews."),
            ("Which neighbourhood is our hotel in? A friend wants to meet nearby.",
             "Casa Alfama Azul is on Rua dos Remédios in Alfama. Suggest meeting at Miradouro de Santa Luzia, a short walk away."),
        ],
    },
    {
        "title": "Side project: invoice app",
        "facts": [
            ("I'm building an invoice app with FastAPI and Postgres 16. Payments go through Stripe and the webhook endpoint is /hooks/stripe.",
             "Good stack. Verify the Stripe signature on /hooks/stripe using the raw request body, and make the handler idempotent with the event id, since Stripe retries."),
            ("Invoices must use the format INV-2024-0001 and reset numbering every January. Tax is 21% VAT for my customers.",
             "So numbers like INV-2024-0001, resetting each January, with 21% VAT. Generate numbers inside a transaction with a per-year sequence table so two invoices can't get the same number."),
        ],
        "questions": [
            ("What invoice number format did we decide on?",
             "The format is INV-2024-0001, with the counter resetting every January. Keep the per-year sequence table so numbers stay unique."),
            ("Stripe events are arriving twice. Where is my webhook and what should I check?",
             "Your webhook is /hooks/stripe. Stripe retries until it gets a 2xx, so store each event id and skip ones you've already processed; also check the signature with the raw body."),
            ("What VAT rate should the PDF show?",
             "Show 21% VAT, as you set for your customers, with the net amount, the VAT amount and the total on separate lines."),
        ],
    },
]


def build():
    t = 1715000000.0
    out = []
    for ci, c in enumerate(CONVS):
        pairs = list(c["facts"])
        fill = FILLER[:]
        rng.shuffle(fill)                     # each filler exchange appears once per conversation
        pairs += fill[:4]
        for k, q in enumerate(c["questions"]):
            pairs += fill[4 + 2 * k: 6 + 2 * k] + [q]
        mapping, parent = {}, None
        for k, (u, a) in enumerate(pairs):
            for role, text in (("user", u), ("assistant", a)):
                nid = f"c{ci}-n{len(mapping)}"
                t += rng.randint(20, 400)
                mapping[nid] = {"id": nid, "parent": parent, "children": [],
                                "message": {"author": {"role": role}, "create_time": t,
                                            "content": {"content_type": "text", "parts": [text]}}}
                if parent:
                    mapping[parent]["children"].append(nid)
                parent = nid
        out.append({"title": c["title"], "id": f"sample-{ci + 1}", "mapping": mapping, "current_node": parent})
        t += 86400 * 3
    return out


if __name__ == "__main__":
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "chat-analyzer", "sample-conversations.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(build(), fh, ensure_ascii=False, indent=1)
    print(path)
