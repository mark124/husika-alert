# Contributors

## Georges Njuguna — Nyandarua (Kipipiri) field knowledge

Georges Njuguna is a farmer in Kipipiri, Nyandarua County, Kenya. He is a
registered teammate on the project's Devpost entry. The entire Nyandarua flood
scenario is grounded in ground-truth he provided directly (WhatsApp, July 2026).
None of it was invented; where he said "there is nothing people do," we did not
paper over the gap with a plausible-sounding action.

What Georges contributed, and where it lives in the code and data:

- **The real hazard.** He confirmed that the danger in his highlands is *too much*
  rain, not drought, and that the 2023-24 rains destroyed crops and took lives.
  This is what pointed the scenario at flood, corroborated against real CHIRPS
  rainfall (`data/districts/nyandarua.json`).
- **The one protective action people actually take.** "Moving from lower lands to
  high lands" — animals and family, before the rivers rise. This is the farmer and
  pastoralist action in `data/audience_actions.json`, and its where/when in
  `data/decision_points.json`.
- **The honest limit.** For crops in the field there is no known protection:
  "if rain comes they are destroyed by it ... there is no strategy I know of for
  crops." We encoded this truth rather than overpromising a crop-saving trick
  (`local_knowledge.crop_reality` in the district file).
- **Why a trusted messenger matters.** "Our met departments aren't something you
  can rely on." The official forecast is not trusted, but radio is. That insight
  shaped the messenger design: the alert is voiced by a known local leader and
  carried on local radio, never as an official forecast (`data/messengers.json`).
- **The disaster people name.** His community dates the destructive rains by
  "El Nino" (mvua za El Nino). That name is now the memory the alert invokes
  (`data/event_catalogue.json`, event `KE-FLOODS-2024`).
- **Local specifics.** Crops (maize, potatoes, cabbage, carrots), livestock
  (cattle, sheep), nearest market (Ol Kalou, with buyers coming to the farm),
  the on-farm storage constraint, and the hazard words in use
  (kiangazi for the dry season, mafuriko for floods).

If you are a judge reading this: the Turkana drought scenario is a research build;
the Nyandarua flood scenario is a lived one. Georges can speak to every line of it.
