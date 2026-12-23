---
title: "Pinning Arrow"
section: Ability Metadata
rulebook_version: V8.08 "Spongy"
generated_by: scripts/meta_build.py
---

# Pinning Arrow

> Engulfing Specialty Arrow: the player struck is Stopped for 30 seconds.

| | |
| --- | --- |
| Type | Specialty Arrow (specialty-arrow) |
| School | Sorcery |
| Range | - |
| Incantation | "Pinning Arrow" |
| Materials | Arrow with yellow head cover labeled 'Pinning'. |
| Magical | no |
| Roles | control · for: enemy |
| Capabilities | castable-while-moving, holds-in-place |
| Rule text | [rules/magic-and-abilities/pinning-arrow.md](../../rules/magic-and-abilities/pinning-arrow.md) · [interoperability](../../interoperability/abilities/pinning-arrow.md) |

## Who has it

| Class | Level | Cost | Max | Frequency | Uses | Per | Charge | (m)/(ex) | Range | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Archer | 1st | - | - | 1 Arrow / Unlimited | 1 arrows | unlimited | - | (ex) | - | Pick two of three |
| Archer | 3rd | - | - | 1 Arrow / Unlimited | 1 arrows | unlimited | - | (ex) | - | Pick two of three |
| Archer | 5th | - | - | 1 Arrow / Unlimited | 1 arrows | unlimited | - | (ex) | - | Pick two of three |
| Archer | 1st | - | - | 1 Arrow / Unlimited | 1 arrows | unlimited | - | (ex) | - | Look The Part |
| Scout | 4th | - | - | 1 Arrow / Unlimited | 1 arrows | unlimited | - | (ex) | - | Pick one |

> The rulebook disagrees with itself: this ability's header says Scout 5th, the Scout page says 4th. The class page is used.

## What it does

| # | Effect | On | For them | Details | From |
| --- | --- | --- | --- | --- | --- |
| e1 | **Stops** | struck-player | harm | 30 s; when a weapon, arrow or ball strikes the subject or their armor | E1 |

## Properties

- **engulfing**: Engulfing *(E2)*

## Names in the text

- state **stopped**: mentions *(E1)*
- mechanic **engulfing**: mentions *(E2)*
- mechanic **specialty-arrows**: mentions *(E1)*

## What can stop or blunt it

Derived from the other records: abilities and traits that make their bearer immune, resistant or unaffected in a way that covers this ability.

| Protection | How | Who has it |
| --- | --- | --- |
| [Missile Block](missile-block.md) | Can block it by hand | Monk |
| [Song of Freedom](song-of-freedom.md) | Cannot receive stopped, frozen, insubstantial | Bard |
| [Adaptive Protection](adaptive-protection.md) | Immune (chosen School) | Healer, Scout |
| [Adaptive Blessing](adaptive-blessing.md) | Resistant (chosen School, next ability) | Healer |
| [Blessed Aura](blessed-aura.md) | Resistant to the next source | Healer |
| [Blessing Against Harm](blessing-against-harm.md) | Resistant to the next source | Healer, Wizard |
| [Sanctuary](sanctuary.md) | Unaffected by hostile actions within 20ft | Monk |
| [Protection from Projectiles](protection-from-projectiles.md) | Unaffected by projectiles except magic balls | Healer |
| [Song of Deflection](song-of-deflection.md) | Unaffected by projectiles except magic balls | Bard |

## Similar abilities

| Relation | Ability | Differences |
| --- | --- | --- |
| same-effects-different-numbers | [Entangle](entangle.md) | Stops: 30 s vs 60 s; delivery: specialty-arrow vs magic-ball; school: Sorcery vs Subdual |
| same-effects | [Hold Person](hold-person.md) | property only in Pinning Arrow: engulfing; delivery: specialty-arrow vs verbal; school: Sorcery vs Command; range: - vs 20' |
| does less than | [Lightning Bolt](lightning-bolt.md) | Stops: 30 s vs 60 s; only Lightning Bolt: Weapon Destroying (this magic ball) (struck-player, instant); only Lightning Bolt: Armor Breaking (this magic ball) (struck-player, instant); only Lightning Bolt: Inflicts a wound (struck-player, instant); delivery: specialty-arrow vs magic-ball; school: Sorcery vs Flame |
| is given by | [Artificer](artificer.md) | only Pinning Arrow: Stops (struck-player, 30 s); only Artificer: Allows equipment (bearer, permanent); only Artificer: Grants Greater Mend (bearer, permanent); only Artificer: Changes Mend (bearer, permanent); only Artificer: Changes Mend (bearer, permanent); only Artificer: Changes how often abilities can be used (bearer, permanent); only Artificer: Changes how often abilities can be used (bearer, permanent); only Artificer: Changes how often abilities can be used (bearer, permanent) |
| overlap | [Song of Power](song-of-power.md) | only Pinning Arrow: Stops (struck-player, 30 s); only Song of Power: Speeds up Charging (friendly-players, while chanting); only Song of Power: Stops (bearer, while chanting); restriction only in Song of Power: players-benefit-once; ends when only in Song of Power: chant-stops, moves-from-start; property only in Pinning Arrow: engulfing; property only in Song of Power: chant; delivery: specialty-arrow vs enchantment |

## Rule text, sentence by sentence

Every sentence and the items that cite it.

| Id | Sentence | Captured as |
| --- | --- | --- |
| E1 | A player struck by this arrow is Stopped for 30 seconds. | effect e1 (Stops); names stopped; names specialty-arrows |
| E2 | Engulfing. | property engulfing; names engulfing |

---
*Generated by `scripts/meta_build.py` from `metadata/source/records/pinning-arrow.json` and the V8.08 "Spongy" rules.*
