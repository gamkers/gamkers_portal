"""Where people can find and join GAMKERS: one list used across the landing page.

To update a follower count or add a platform, change it here only. A platform
without a count shows its join button with no number.
"""

DISCORD_URL = "https://discord.gg/9MWjDM3cTy"

# Finishing the Arena (the CTF terminal on the landing page) sends players here
# to claim their special role.
ARENA_DISCORD_URL = "https://discord.gg/vNhKcs7AUV"

# "Invite us to your college" opens a WhatsApp chat with the team.
COLLEGE_INVITE_URL = "https://api.whatsapp.com/send?phone=918778672797&text=Hi%20Gamkers%2C%20we%27d%20like%20to%20invite%20you%20for%20an%20event%20at%20our%20college"

SOCIALS = [
    {
        "key": "instagram",
        "name": "Instagram",
        "handle": "@gamkers",
        "url": "https://www.instagram.com/gamkers/",
        "count": 200, "unit": "K", "label": "followers",
        "action": "Follow",
        "blurb": "Daily reels on gadgets, hacks and security tips.",
    },
    {
        "key": "youtube",
        "name": "YouTube",
        "handle": "@gamkeryt",
        "url": "https://www.youtube.com/@gamkeryt/featured",
        "count": 10, "unit": "K", "label": "subscribers",
        "action": "Subscribe",
        "blurb": "Tutorials, tool walkthroughs and event recordings.",
    },
    {
        "key": "discord",
        "name": "Discord",
        "handle": "GAMKERS",
        "url": DISCORD_URL,
        "count": 3.7, "unit": "K", "label": "members",
        "action": "Join server",
        "blurb": "Ask doubts, team up for CTFs and hear about events first.",
    },
    {
        "key": "linkedin",
        "name": "LinkedIn",
        "handle": "Gamkers",
        "url": "https://www.linkedin.com/company/gamkers/",
        "count": None, "unit": "", "label": "",
        "action": "Follow",
        "blurb": "Community news, partnerships and opportunities.",
    },
    {
        "key": "whatsapp",
        "name": "WhatsApp",
        "handle": "Community group",
        "url": "https://chat.whatsapp.com/LBS38S3fEJO3KhdYgKaHcg",
        "count": None, "unit": "", "label": "",
        "action": "Join group",
        "blurb": "Event announcements and registration links.",
    },
]
