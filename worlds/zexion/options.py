"""Player options.

The randomizer's own settings are named as the game's menu labels them, described with the
blurb the game shows for each, and their values named by the game's labels for them
(docs/re/randocells.md, "The randomizer menu's settings"). Every one of them but Starting
Location (start_room) and Safety is Custom mode's: with a preset mode it must stay 'preset', as
in the game, where changing one makes the mode Custom. Colorizer has no option: the game treats
it as the player's own (the mode check and the mode buttons leave it), so it stays as the menu
has it.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import Any

from Options import (
    Choice,
    DeathLink,
    DefaultOnToggle,
    NamedRange,
    OptionDict,
    OptionError,
    PerGameCommonOptions,
    Range,
    StartInventoryPool,
    TextChoice,
    Toggle,
)

from . import custom


class Mode(Choice):
    """The game's own randomizer mode, with its items, starting items and settings.
    Easy: "An easier mode. Start with Navcore and Power Cartridge. More energy tanks and
    missiles to be found."
    Standard: "Standard difficulty. Start with a random weapon." Each seed draws it, as the
    game does: the Machine Gun, Force Blaster, Snake or Lance.
    OHKO: "No energy tanks at all. Can teleport to two locations."
    Custom: "Use custom rules.": every setting below, from custom_base's.
    Easy, Standard and OHKO are each the game's preset exactly, their items drawn for each seed
    as the game draws them for a new game (Standard's weapon and every mode's filler): only
    Starting Location (start_room) and Safety can be changed with them, as in the game. With
    the OS Install Disks goal, OHKO's Gates Vanilla becomes Unlocked (see Goal), so the game
    then shows an OHKO seed as Custom."""

    display_name = "Mode"
    option_easy = 0
    option_standard = 1
    option_ohko = 2
    option_custom = 3
    default = 1


class CustomBase(Choice):
    """Custom mode only: the preset whose items, amounts and settings Custom starts from, the
    values every 'preset' below stands for."""

    display_name = "Custom Base"
    option_easy = 0
    option_standard = 1
    option_ohko = 2
    default = 1


class Amount(NamedRange):
    """An amount of the menu's first screen, or Start Keys; 'preset': the mode's (Custom:
    custom_base's)."""

    range_start = 0
    special_range_names = {"preset": -1}
    default = -1

    @classmethod
    def get_option_name(cls, value: int) -> str:
        return "Preset" if value == cls.default else str(value)


class StartingEnergyTanks(Amount):
    """Choose the items you start the game with.
    Custom mode only. 0 to 40, with Item Pool Energy Tanks 40 at most together."""

    display_name = "Starting Energy Tanks"
    range_end = custom.MAX_ENERGY


class PoolEnergyTanks(Amount):
    """Choose the items to find throughout the world.
    Custom mode only. 0 to 40, with Starting Energy Tanks 40 at most together."""

    display_name = "Item Pool Energy Tanks"
    range_end = custom.MAX_ENERGY


class StartingMissiles(Amount):
    """Choose the items you start the game with.
    Custom mode only. 0 to 999, with Item Pool Missiles 999 at most together. You start with
    each ten as a Missile Box and the rest as Missile Containers."""

    display_name = "Starting Missiles"
    range_end = custom.MAX_AMMO


class PoolMissiles(Amount):
    """Choose the items to find throughout the world.
    Custom mode only. 0 to 999, with Starting Missiles 999 at most together, and no more than
    the menu allows: ten for each place the pool's keys, items, Energy Tanks and Mega Bombs
    leave free. Above what fits, some come in Missile Boxes of ten. Refused, though the menu
    allows it, where the boxes and the rest would be more items than the pool's places (see
    Bulk Missiles and Box Compression)."""

    display_name = "Item Pool Missiles"
    range_end = custom.MAX_AMMO


class StartingMegaBombs(Amount):
    """Choose the items you start the game with.
    Custom mode only. 0 to 999, with Item Pool Mega Bombs 999 at most together. Not supported
    yet: anything above 0 is refused, as the client cannot start a game with Mega Bombs."""

    display_name = "Starting Mega Bombs"
    range_end = custom.MAX_AMMO


class PoolMegaBombs(Amount):
    """Choose the items to find throughout the world.
    Custom mode only. 0 to 999, with Starting Mega Bombs 999 at most together, and no more
    than the menu allows: ten for each place the pool's keys, items, Energy Tanks and missiles
    leave free. Above what fits, some come in Bomb Boxes of ten. Refused, though the menu
    allows it, where the boxes and the rest would be more items than the pool's places (see
    Bulk Bombs and Box Compression)."""

    display_name = "Item Pool Mega Bombs"
    range_end = custom.MAX_AMMO


class CustomItems(OptionDict):
    """Custom mode only: each of the menu's 27 items, by the game's name, and its state:
    start (":Starting Item": "Choose the items you start the game with."), pool (found
    throughout the world: "Choose the items to find throughout the world."), random
    (":Random": a coin flip between the two) or excluded (":Excluded": neither). Items not
    listed keep custom_base's state. With Guns First on, an upgrade started without its gun
    starts as the gun: the world holds each gun and its upgrade as one progressive item. With
    it off, each upgrade starts as itself."""

    display_name = "Starting Items and Item Pool"
    valid_keys = [name for name, _ in custom.MENU_ITEMS]
    default: dict[str, Any] = {}


class Setting(Choice):
    """A setting of the menu's Edit Options screen (``bits``: its byte t)."""

    option_off = 0
    option_on = 1
    option_preset = 2
    default = 2
    bits: tuple[int]


class RandomGun(Setting):
    """Start the game with a random gun.
    Custom mode only; 'preset': the mode's."""

    display_name = "Random Gun"
    bits = (custom.RANDOM_GUN,)


class GunsFirst(Setting):
    """Guns will be found before their upgrade that specifically requires them.
    Custom mode only; 'preset': the mode's. On, each gun and its upgrade are one progressive
    item ("Progressive Machine Gun": the gun, then its upgrade); off, each upgrade (Pulse Wave,
    Pentashot, Tunneler, Focal Crystal, Plasma Burst) is an item of its own, of no use without
    its gun."""

    display_name = "Guns First"
    bits = (custom.GUNS_FIRST,)


class BulkMissiles(Setting):
    """Missile containers will all be in boxes of ten.
    Custom mode only; 'preset': the mode's."""

    display_name = "Bulk Missiles"
    bits = (custom.BULK_MISSILES,)


class BulkBombs(Setting):
    """All mega bombs will be in boxes of ten.
    Custom mode only; 'preset': the mode's."""

    display_name = "Bulk Bombs"
    bits = (custom.BULK_BOMBS,)


class BoxCompression(Setting):
    """Missiles and bombs will be put into boxes more. Other items will also appear.
    Custom mode only; 'preset': the mode's."""

    display_name = "Box Compression"
    bits = (custom.BOX_COMPRESSION,)


class ScavengerMode(Setting):
    """The game's text: "Can only replenish missiles and bombs from scrap items". More than
    Scrap refills you, though. Custom mode only; 'preset': the mode's, off in every preset.
    Enemies drop no missiles or Mega Bombs. Saving tops you up to 1 missile (5 with the
    X-Missile) and 1 Mega Bomb. Each Missile Container, Mega Bomb or box fills you by what it
    adds, once; the X-Missile and Javelin Missiles add a few; and each Scrap works once. The
    seed keeps at least 10 Scrap among your items; those in your own world are all Scrap Metal,
    which gives no Mega Bombs.
    Where a way asks for Missile Containers or Mega Bombs the logic counts at most 1 of each
    (5 Missile Containers with the X-Missile). A location that needs more is left out:
    Secret Shuffle's, and with some items excluded, others."""

    display_name = "Scavenger Mode"
    bits = (custom.SCAVENGER,)


class DoubleTeleport(Setting):
    """Be able to teleport to a random second location.
    Custom mode only; 'preset': the mode's. The second location is any room but the start; the
    game's logic counts one of the eight flagged rooms only once your Energy (doubled with the
    Magnus Armor), missiles, Mega Bombs, 10 per box and the menu's items owned (but the Navcore
    and the Magnus Armor) add up to 27, so the world draws one only when your starting items do.
    It draws among the rooms with which the starting items collect a location."""

    display_name = "Double Teleport"
    bits = (custom.DOUBLE_TELEPORT,)


class XCrystals(Setting):
    """Removes crystal blocks that are destroyed by plasma.
    Custom mode only; 'preset': the mode's."""

    display_name = "X Crystals"
    bits = (custom.X_CRYSTALS,)


class XBlocks(Setting):
    """Removes cracked blocks that are destroyed by missiles.
    Custom mode only; 'preset': the mode's."""

    display_name = "X Blocks"
    bits = (custom.X_BLOCKS,)


class AbridgedFinale(Setting):
    """Victory is achieved when you first grab Zexion in the core.
    Custom mode only; 'preset': the mode's. Not with the OS Install Disks goal."""

    display_name = "Abridged Finale"
    bits = (custom.ABRIDGED_FINALE,)


class SecretShuffle(Setting):
    """Allows an item to be placed in the 7th layer.
    Custom mode only; 'preset': the mode's. On adds a 155th location, the Bomb Box at X48 Y20
    ("??? 48,20"), but not with Scavenger Mode."""

    display_name = "Secret Shuffle"
    bits = (custom.SECRET_SHUFFLE,)


class ObscureMajors(Setting):
    """Major items will not be identified when revealed on map.
    Custom mode only; 'preset': the mode's."""

    display_name = "Obscure Majors"
    bits = (29,)


class ObscureMinors(Setting):
    """Minor items will not be identified when revealed on map.
    Custom mode only; 'preset': the mode's."""

    display_name = "Obscure Minors"
    bits = (38,)


class ObscureClass(Setting):
    """Obscures whether or not items are major or minor.
    Custom mode only; 'preset': the mode's."""

    display_name = "Obscure Class"
    bits = (41,)


class ShowObtainable(Setting):
    """The map screen will display the items currently obtainable to you according to logic.
    Custom mode only; 'preset': the mode's."""

    display_name = "Show Obtainable"
    bits = (11,)


class Hints(Choice):
    """Custom mode only; 'preset': the mode's.
    None: Navigation rooms will give no hints.
    Vanilla: Navigation rooms will reveal the same sections of the map that they do in the base
    game.
    Vanilla+: Navigation rooms reveal the sections of the map that they do in the base game
    plus hidden items.
    Small: Navigation rooms will give small sized hints.
    Normal: Navigation rooms will give normal sized hints.
    Large: Navigation rooms will give large sized hints.
    Full Map: Navigation rooms will reveal the full map.
    Revealed: Map will be fully revealed from the start."""

    display_name = "Hints"
    option_none = 0
    option_vanilla = 1
    option_vanilla_plus = 2
    option_small = 3
    option_normal = 4
    option_large = 5
    option_full_map = 6
    option_revealed = 7
    option_preset = 8
    default = 8
    bits = custom.HINTS


class Gates(Choice):
    """Custom mode only; 'preset': the mode's.
    Off: Hyperspace gates are disabled.
    Vanilla: Gates require the four keys to access all like in the base game.
    Unlocked: Gates can be opened one by one by visiting their locations.
    Open: Gates can be moved through freely. (The R'talva gate is locked before defeating
    Aesos) The seed's logic then travels by gate, as the game's logic does, but not from the
    R'talva gate.
    The core's own door takes the four keys whatever this is. With the OS Install Disks goal,
    which places no keys, Vanilla (yours, or OHKO's in any mode) becomes Unlocked, and the
    generator's log says so."""

    display_name = "Gates"
    option_off = 0
    option_vanilla = 1
    option_unlocked = 2
    option_open = 3
    option_preset = 4
    default = 4
    bits = custom.GATES


class Safety(Choice):
    """Any mode; 'preset': the mode's. OHKO takes Light or Off only.
    Light: Energy Tanks and items are taken into account for some combat encounters.
    Early: More Energy Tanks and Equipment are required for certain tough early game
    situations.
    Normal: More Energy Tanks and Equipment are required for certain tough situations.
    Off: Energy Tanks and Equipment are not taken into account for tough combat encounters."""

    display_name = "Safety"
    option_light = 0
    option_early = 1
    option_normal = 2
    option_off = 3
    option_preset = 4
    default = 4
    bits = custom.SAFETY


class StartKeys(Amount):
    """Custom mode only; 'preset': the mode's. Keys in your start_inventory_from_pool add to these,
    which are the first ones from the Alpha Key (a start_inventory key the item pool holds is
    refused: take it from the pool).
    0: Start the game with no keys.
    1: Start the game with 1 key.
    2: Start the game with 2 keys.
    3: Start the game with 3 keys.
    4: Start the game with all 4 keys."""

    display_name = "Start Keys"
    range_end = 4
    bits = custom.START_KEYS


# Starting Location's rooms, in the menu's order: value n is start-table room n - 1
# (docs/re/randocells.md, "Starting Location and the second teleport target").
ROOM_NAMES = (
    "exodia", "upper_tower", "below_junkyard", "below_arena", "tower_gauntlet",
    "top_of_pulsava", "landing_pod", "guardia_lab", "ocean_cliff", "vallahar", "jungle_entry",
    "guardia_tower", "kresezoa_cave", "tarazors_nest", "lower_tower", "ktarel_sub",
    "spider_caves", "open_cave", "machinus_entry", "upper_machinus", "near_colossus",
    "near_orballus", "crysmoon_entry", "lower_machinus", "white_crysmoon", "below_machinus",
    "fijedar_lab", "fijedar_entry", "deep_crysmoon", "rtalva", "phobyss_entry",
    "magma_chamber", "vulknor_entry", "waste_zone",
)  # fmt: skip
RANDOM_START = 0  # then each room n at n + 1: the menu's Starting Location values


def _make_start_room() -> type[Choice]:
    attrs: dict[str, Any] = {"option_random_start": RANDOM_START}
    attrs |= {f"option_{name}": i + 1 for i, name in enumerate(ROOM_NAMES)}
    attrs["default"] = RANDOM_START  # the game's menu's (docs/re/randocells.md)
    attrs["display_name"] = "Starting Location"
    attrs["__module__"] = __name__  # so the class pickles: it is found as options.StartRoom
    attrs["__qualname__"] = "StartRoom"
    attrs["__doc__"] = (  # one line each, as a docstring is (the YAML templates' comments)
        "Any mode. random_start (the default, as in the game's menu): Start in a random\n"
        "location: the game's own rule, a room from which your starting items reach locations\n"
        "and every item reaches Zexion's core (core goal) or the Landing Pod (OS Install Disks\n"
        "goal), and no room the game flags unless you start with 27 or more of Energy Tanks,\n"
        "missiles, Mega Bombs and items together ('random' is random_start too). Or one of\n"
        "the game's 34 rooms, by its name in the menu: a room from which your starting items\n"
        "reach no location, or every item does not reach the core (core goal) or the Landing\n"
        "Pod (OS Install Disks goal), is refused (where the starting weapon is drawn, as in\n"
        "Standard, only if none suits it). In any game, alone or in a multiworld, the few\n"
        "items that open your start are placed in your own world, in the area around your\n"
        "start: each where you can already reach it. Items your non_local_items keep out of\n"
        "your world are not. If every item that opens your start (alone, or with another)\n"
        "is, or you exclude or plando every location your starting items reach, or so many\n"
        "that two items that open it together no longer fit, the generator warns, naming\n"
        "which, and generation may fail."
    )

    @classmethod
    def from_text(cls: type[Choice], text: str) -> Choice:
        if text.lower() == "random":
            return cls(RANDOM_START)
        return Choice.from_text.__func__(cls, text)

    attrs["from_text"] = from_text
    return type("StartRoom", (Choice,), attrs)


StartRoom = _make_start_room()


class AllowAssists(Toggle):
    """Allow the game's assist menu (pause, OPTIONS, ASSIST: save states, less damage and the
    like). Off: ASSIST is locked in this seed's saves. The host can unlock it during the game
    from the server console, with your player name: /send YOURNAME Assist Unlock (on
    archipelago.gg, the command box on the room page, which only whoever created the room
    sees)."""

    display_name = "Enable Assist Options"


class AreaMapHints(DefaultOnToggle):
    """Area Maps become Intel Chips: each one you get, found or sent to you, hints where one of
    your upgrades, keys or OS Install Disks is. Intel Chips don't reveal the map. Off: Area
    Maps work as in the normal game, revealing the map around where they lie, and stay in your
    own world. With Scavenger Mode and the OS Install Disks goal, the disks may leave none."""

    display_name = "Area Map Hints"


class Goal(Choice):
    """What wins the game.
    Core: find the four keys, grab Zexion in the core and reach the ending. The seed only makes
    sure you can reach the four keys and Zexion: the escape and final battle after the grab are
    yours to finish, and may need items it doesn't make sure of (such as the Zenith Thrusters).
    The game's Abridged Finale, a Custom-mode setting, ends the game at the grab instead.
    OS Install Disks: find enough OS Install Disks (the next two options), then save at the
    Landing Pod's save point (Kresezoa 16,13, whichever room you started in) and answer YES to
    RETURN HOME WITH THE DISKS?. The seed makes sure you can reach the Landing Pod. The keys are
    not placed, so Gates Vanilla (OHKO's, or Custom's gates: vanilla), whose hyperspace gates
    take all four keys, becomes Unlocked, even if you start with keys (Start Keys or
    start_inventory): the gates then take no keys, only two of them visited. The scanner at
    Guardia 42,26, outside the core's door, which shows where the keys are in the normal game,
    tells you how many disks you need."""

    display_name = "Goal"
    option_core = 0
    option_os_install_disks = 1
    default = 0


class OSInstallDisks(Range):
    """OS Install Disks goal only: how many disks are placed. They replace filler items: the Scrap
    first (the keys' four places among it), then Area Maps, so there are fewer Intel Chips (or
    Area Maps), then Energy Shields. Each seed draws its filler as the game does: Easy and
    Standard 27 filler items, on average about 17 Scrap (traps take some of it: Trap Percentage),
    5 Area Maps and 5 Energy Shields, and OHKO 32, 4 of them for the locations it leaves out. In
    Easy, Standard and OHKO the 30 disks always fit; in Custom your pool sets the numbers.
    With Scavenger Mode the disks take Area Maps (Intel Chips) first, then Energy Shields, so with
    12 or more expect no Intel Chips and usually no Energy Shields, and Scrap only past the 10
    the seed keeps. 30 fit with the default Custom pool; where they don't, generation stops and
    says how many do.
    Excluded locations can hold only filler: Scrap, traps, Area Maps (Intel Chips with Area Map
    Hints on) and Energy Shields. An Easy or Standard seed has 31 of them (32 in OHKO; in Custom
    your pool sets it), counting the keys' places, and each disk takes one, so many excluded
    locations can stop a seed with many disks:
    generation then stops with an error saying so, unless the other players' filler makes up the
    difference. Where there is not enough filler for the disks, ten Missile Containers or Mega
    Bombs become a box and nine Scrap Metal, as the game makes filler when it runs short. The
    disks placed and any in start_inventory can be 99 at most, the most the pause screen and the
    file select show.

    A limit with other players: once progression is placed, Archipelago lets only filler, traps
    and the items of players on accessibility minimal go in the locations of a player on minimal
    that are still empty and that it finds unreachable (none in most seeds, up to about 35 in
    the others, in the runs below). With this goal and accessibility full, in a multiworld with
    such a player, the disks take the filler those locations need, and generation can stop with
    "No more spots to place 1 items", naming a Navcore (your only item classified useful), or
    with "Unable to fill all locations" or "Not enough locations for progression items". With
    two Zexion players, one on full and one on minimal, both at 16 disks 1 seed in 100 stopped,
    and both at 30, 28 in 100 (5 in 100 with the other player on the core goal). Fewer disks
    make it rarer. It did not happen in 100 seeds with the other player on accessibility items,
    or with you on the core goal.

    With Scavenger Mode, Scrap is all the filler the disks may leave, so naming it in local_items
    or non_local_items can stop generation in a multiworld in the same way."""

    display_name = "OS Install Disks"
    range_start = 1
    range_end = 30
    default = 16


class OSInstallDisksRequired(Range):
    """OS Install Disks goal only: how many disks you need to win (no more than OS Install
    Disks plus any disks in start_inventory)."""

    display_name = "OS Install Disks Required"
    range_start = 1
    range_end = 30
    default = 12


class TrapPercentage(Range):
    """Percentage of the item pool's Scrap (Scrap Metal, Scrap Energy and Scrap Chunk, its
    filler) that becomes traps, rounded to the nearest whole trap. Easy, Standard and OHKO seeds
    usually have 2 or 3 traps at 15 (1 to 4). Only the Scrap left after everything else takes its
    share becomes traps: the locations the seed leaves out and, with the OS Install Disks goal,
    the disks take theirs first, so a disks seed may have few or none. With Scavenger Mode at
    least 10 Scrap stay, whatever this says. 0: no traps. Which trap
    each one is: the two weights below.

    A trap does what the enemy it copies does on touch, for about 12 seconds (the enemies' last
    about 4): the Disruption Trap is the Phazo's (your energy weapons don't fire; missiles and
    Mega Bombs do; an Energy Shield doesn't stop it), the Disorient Trap the Balorb's wave (your
    controls are reversed). The game's AILMENTS assist setting doesn't change traps. A trap
    goes off as it reaches you, with its popup, once you are in play. In a Zexion world a trap
    looks like one of its owner's upgrades, keys or OS Install Disks."""

    display_name = "Trap Percentage"
    range_start = 0
    range_end = 100
    default = 15


class DisruptionTrapWeight(Range):
    """How likely each trap is to be a Disruption Trap (the Phazo's touch: your energy weapons
    don't fire for about 12 seconds), against the Disorient Trap's weight. 0: none."""

    display_name = "Disruption Trap Weight"
    range_start = 0
    range_end = 100
    default = 50


class DisorientTrapWeight(Range):
    """How likely each trap is to be a Disorient Trap (the Balorb's wave: your controls are
    reversed for about 12 seconds), against the Disruption Trap's weight. 0: none. With both
    weights 0 there are no traps."""

    display_name = "Disorient Trap Weight"
    range_start = 0
    range_end = 100
    default = 50


# The sprites that come with the game (its Files/Alt Sprites folders), as CHANGE SPRITE names
# them, by the option's value.
BUILT_IN_SPRITES = {1: "Nyatu", 2: "Hunter X"}
# The save holds the chosen sprite's name in 33 bytes, NUL-terminated (docs/re/memory.md,
# "The player's sprite"). A local sprite's folder ends in _Project, which its name does not.
SPRITE_NAME_BYTES = 32
SPRITE_FOLDER_SUFFIX = "_project"


class PlayerSprite(TextChoice):
    """Your character's sprite, set once: when your Archipelago game is started in a new save.
    Cosmetic: no effect on logic or on where items are. default: the game's standard character in
    its standard colors, whatever you used last; only the new save gets them, and your own colors
    stay as they are. A named sprite starts in its own colors, or in those you gave it in CHANGE
    SPRITE. As when you pick it there, its colors also become the game's current ones: later new
    games can start in them until another look is put on or you restart the game. nyatu or hunter_x:
    the sprites that come with the game. Any other text is a sprite you have added (from the Steam
    Workshop, or your own), by the name CHANGE SPRITE shows for it. CHANGE SPRITE is in the game's
    RANDOMIZER menu; in an Archipelago or randomizer save it is under pause, OPTION MENU, RANDO,
    RANDO SETTINGS. A name is at most 32 bytes: 32 plain English letters, digits, spaces or
    brackets; accented and non-Latin characters count for more. Generation can't know which sprites
    you have: where none installed on the PC you play on has the name, or its files can't be used,
    the new save gets the default look and the client says so. Capital letters and spaces at the
    ends don't matter. random is Archipelago's own and draws among default, nyatu and hunter_x;
    Random, Default, Natu, Nyatu and Hunter X are reserved: they can't be used to ask for a sprite
    of your own. Put a name of only digits, or yes, no, on, off, true or false, in quotes. CHANGE
    SPRITE's random choice is passed over for the new save and left as you had it. CHANGE SPRITE
    works as ever in the game, but a change made there is currently lost at the next save, teleport
    or load, which put back the save's first sprite (the game's own bug, with the mod or without).
    Does nothing on Linux or the Steam Deck, where the game has no sprites to choose."""

    display_name = "Player Sprite"
    option_default = 0
    option_nyatu = 1
    option_hunter_x = 2
    alias_natu = 0  # what CHANGE SPRITE calls the default character
    default = 0

    @classmethod
    def from_any(cls, data: Any) -> PlayerSprite:
        if data is None:  # a YAML value left blank, or null
            return cls(cls.default)
        if isinstance(data, bool):  # YAML's true, yes, on and their opposites
            raise OptionError(
                "Player Sprite: YAML reads yes, no, true, false, on and off as a switch. Put a "
                'sprite\'s name in quotes: player_sprite: "on".'
            )
        if type(data) is int and data in cls.name_lookup:
            return cls(data)
        # Anything else is a name, a number too (a YAML name of only digits).
        name = str(data).strip()
        return cls.from_text(name) if name else cls(cls.default)

    @classmethod
    def validate_text(cls, value: str) -> None:
        name = value
        if name.casefold().endswith(SPRITE_FOLDER_SUFFIX):
            name = name[: -len(SPRITE_FOLDER_SUFFIX)]
        shown = value if len(value) <= 40 else value[:37] + "..."
        # Control characters, line and paragraph separators and lone surrogates. The rest are
        # real names' characters: the ideographic and no-break spaces and the joiners among them.
        if any(unicodedata.category(c) in ("Cc", "Zl", "Zp", "Cs") for c in name):
            raise OptionError(f"Player Sprite: {shown!r} holds a character no sprite name can")
        if len(name.encode("utf-8")) > SPRITE_NAME_BYTES:
            raise OptionError(
                f"Player Sprite: {shown!r} is too long. A sprite's name is at most "
                f"{SPRITE_NAME_BYTES} bytes: {SPRITE_NAME_BYTES} plain English letters, or 10 "
                "Chinese or Japanese characters."
            )

    @property
    def sprite_name(self) -> str:
        """The name the client looks for among the installed sprites, "" for the default, the
        game's standard look."""
        if isinstance(self.value, str):
            return self.value.strip()
        return BUILT_IN_SPRITES.get(self.value, "")


@dataclass
class ZexionOptions(PerGameCommonOptions):
    mode: Mode
    custom_base: CustomBase
    starting_energy_tanks: StartingEnergyTanks
    pool_energy_tanks: PoolEnergyTanks
    starting_missiles: StartingMissiles
    pool_missiles: PoolMissiles
    starting_mega_bombs: StartingMegaBombs
    pool_mega_bombs: PoolMegaBombs
    custom_items: CustomItems
    random_gun: RandomGun
    guns_first: GunsFirst
    bulk_missiles: BulkMissiles
    bulk_bombs: BulkBombs
    box_compression: BoxCompression
    scavenger_mode: ScavengerMode
    hints: Hints
    gates: Gates
    start_room: StartRoom
    double_teleport: DoubleTeleport
    start_keys: StartKeys
    x_crystals: XCrystals
    x_blocks: XBlocks
    abridged_finale: AbridgedFinale
    secret_shuffle: SecretShuffle
    safety: Safety
    obscure_majors: ObscureMajors
    obscure_minors: ObscureMinors
    obscure_class: ObscureClass
    show_obtainable: ShowObtainable
    death_link: DeathLink
    allow_assists: AllowAssists
    area_map_hints: AreaMapHints
    goal: Goal
    os_install_disks: OSInstallDisks
    os_install_disks_required: OSInstallDisksRequired
    trap_percentage: TrapPercentage
    disruption_trap_weight: DisruptionTrapWeight
    disorient_trap_weight: DisorientTrapWeight
    player_sprite: PlayerSprite
    # Archipelago takes these out of the item pool after create_items, as the game's randomizer
    # takes a starting item out of its pool (worlds/zexion/starting.py).
    start_inventory_from_pool: StartInventoryPool


_OPTIONS = ZexionOptions.type_hints.items()
# The amounts by option name, in the menu's and the save's order (custom.START_ENERGY on).
AMOUNTS = tuple(n for n, t in _OPTIONS if issubclass(t, Amount) and t is not StartKeys)
# The settings of Edit Options, by option name: Custom only, unlike start_room and safety.
SETTINGS = tuple(n for n, t in _OPTIONS if t is not Safety and hasattr(t, "bits"))
# What a preset mode refuses to have changed (world.py, read_menu): Custom mode's own options but
# custom_base, which only Custom reads and a preset ignores. The website and the YAML templates
# group these and custom_base after the options of every mode (web_world.py).
CUSTOM_ONLY = (*AMOUNTS, *SETTINGS, "custom_items")
