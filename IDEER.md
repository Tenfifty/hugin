# Hugin: idéer och repon

Idéfilen till mitt TTT om hur jag använder agenter. Hugin är verktygen runt mina agenter (Claude Code och Codex i terminalen). All text ligger som markdown i ett Obsidian-valv. Ta det som passar dig. Varje repos README är manualen.

## Grunden

- För mig är AI-intelligens en utbytbar standardiserad motor. Jag är ok med att hyra den, men jag vill äga min egen struktur och mitt minne. Det är där AI-bolagen har sin lock-in och sin stora vallgrav.
- En agent är inte bättre än sin kontext, så jag har börjat samla in all kontext jag kan: möten, mail, kalender, Slack, dokument och mina egna agentsessioner.
- Det blir dock för mycket information och oklart om man inte har struktureringsjobb som kör regelbundet. Samma sak ser vi hos företag.

## Arbetet med agenter

- Att det är så lätt att göra något som är nästan ok är ett stort kvalitetsproblem. Det är viktigt men svårt att orka fixa det som är nästan bra.
- Jag gillar inte att one-shotta grejer. Jag behöver struktur för att jobba iterativt. Det är enklare att redigera en kortfattad plan själv än att ge feedback.
- Drift är lurigt, så man behöver en kortfattad översikt och sammanfattning av vad som har hänt och vad som händer. Fel och varningar måste också vara lagom tydliga.
- Skillnaden på en anställd assistent och en "guardian angel" (Gwerns term), speciellt språkligt. Mina agenter läser en lista med AI-typiska skrivmönster ([tropes.fyi](https://tropes.fyi)) och en fil med mina egna språkliga rättelser som par av före och efter. När jag har redigerat en text plockar en skill ut de språkliga rättelserna och lägger in dem i filen.

## Från möten, mail och Slack till nuläge

Allt som rör ett projekt samlas i projektets fil: mötessammanfattningar, mail och Slack, som en logg i datumordning. Varje vecka läser ett jobb loggen och uppdaterar projektets sammanfattning av nuläget. En gång i månaden skrivs sammanfattningen om från grunden, så att den inte bara växer. Det är den jag och agenterna läser först, före loggen.

## GTD och agenter

Jag jobbar med GTD och Inbox Zero. Tydliga todos som en agent hittar hamnar i en inkorg i min gtd-fil. Därifrån flyttar jag dem med ett kortkommando, till listan eller till en dag i agendan.

## Publika repon

Alla ligger under [github.com/Tenfifty](https://github.com/Tenfifty). Installera `hugin` först med `pip install -e`, sedan de verktyg du vill ha.

- [hugin](https://github.com/Tenfifty/hugin): delat bibliotek för config och modellanrop (Codex, Claude, Antigravity eller en lokal modell). [CONVENTIONS.md](https://github.com/Tenfifty/hugin/blob/main/CONVENTIONS.md) är kontraktet som alla verktyg följer. Start: `hugin-init`, som sätter upp `~/.config/hugin/` och en valvstruktur.
- [hugin-meetings](https://github.com/Tenfifty/hugin-meetings): spelar in möten och transkriberar lokalt med Whisper. Talarna identifieras mot kalenderns deltagare. Sammanfattningen hamnar i projektets anteckning och kan postas i Slack. Start: `hugin-meet-tui`.
- [hugin-agenda](https://github.com/Tenfifty/hugin-agenda): daglig agenda från kalendern och gtd-filen. Start: `hugin-agenda --today`. Med `hugin-agenda-research` förbereder en agent en gtd-rad i bakgrunden.
- [hugin-council](https://github.com/Tenfifty/hugin-council): samma fråga till två eller tre modeller som inte ser varandra. Svaren läggs ihop till en karta. Start: `hugin-council`.

## Fler verktyg

Inte publika än: hugin-sources, hugin-knowledge, hugin-downloads, hugin-podd och tenfifty-slides.

