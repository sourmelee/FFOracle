"""Retail Android catalogs used to label and validate save data."""
from dataclasses import dataclass
from functools import cached_property, lru_cache
from struct import error as UnpackError, unpack_from

from ..maps.android import parse_android_map_engine
from ..maps.mobile import parse_mpkh_index
from ..services.tables import DataContext


@dataclass(frozen=True)
class MapRecord:
    id: int
    name_id: int
    width: int
    height: int
    layers: int
    spawn: tuple
    retail_range: bool


class MapView:
    """A map that is drawn piece by piece; ``width`` and ``height`` in pixels."""

    def __init__(self, parsed, head, sheet):
        self.parsed, self.head, self.sheet = parsed, head, sheet
        context = {}
        self._render(0, 0, parsed['w'], 1, context)
        self.tile = context['tile_size']
        self.width, self.height = parsed['w'] * self.tile, parsed['h'] * self.tile

    def _render(self, x, y, w, h, context=None):
        from ..maps.render import android_map
        across = self.parsed['w']
        layers = [[cell for row in range(y, y + h) for cell in layer[row * across + x:row * across + x + w]]
                  for layer in self.parsed['layers']]
        return android_map({'w': w, 'h': h, 'layers': layers}, self.sheet, *(
            self.head[key] for key in ('mc_id_slot0', 'variant_slot0', 'mc_id_slot1', 'variant_slot1')), context=context)

    def crop(self, left, top, right, bottom):
        """The pixels of a rectangle inside the map."""
        x, y = left // self.tile, top // self.tile
        w, h = -(-right // self.tile) - x, -(-bottom // self.tile) - y
        x0, y0 = x * self.tile, y * self.tile
        return self._render(x, y, w, h).crop((left - x0, top - y0, right - x0, bottom - y0))


class _NamedFiles:
    """``system_message.dat`` under either of the names that extractors give it."""

    def __init__(self, assets):
        self.assets = assets

    def get(self, name, default=None):
        return self.assets.get(name) or self.assets.get(name.replace('.dat', '.msd')) or default


class SaveCatalog:
    def __init__(self, assets):
        self.assets = assets
        self._records, self._indices, self._choices = {}, {}, {}
        self._map_record = lru_cache(maxsize=2048)(self._read_map)
        self._pack = lru_cache(maxsize=2)(self.assets.get)

    @cached_property
    def data(self):
        return DataContext(self.assets)

    def records(self, kind):
        if kind not in self._records:
            records = self.data.rows(kind) if self.data.available() else ()
            self._records[kind] = {r.id: r for r in records}
        return self._records[kind]

    @cached_property
    def job_progression(self):
        from ..jobs.progression import parse_job_records
        return {job.id: job for job in parse_job_records(self.data.boot)} if self.data.available() else {}

    def label(self, kind, item_id):
        record = self.records(kind).get(item_id)
        return f'{record.name}  [#{item_id}]' if record and record.name else f'#{item_id}'

    def map_name(self, name_id):
        names = self.data.sysmsg().get('MapName', ())
        if name_id is None or not 0 < name_id < len(names):
            return ''
        return names[name_id].get('en', '').split('\n', 1)[0]

    # ------------------------------------------------------- chapters ---
    @cached_property
    def rules(self):
        """:class:`ffd.saves_view.rules.SaveRules`, or None without the Android game data."""
        if not self.data.available():
            return None
        from .rules import SaveRules
        return SaveRules(self.data)

    @cached_property
    def chapters(self):
        """{story bank: title} of the chapters whose maps are in the game data."""
        from ..services.names import AndroidNames
        try:
            names = AndroidNames(_NamedFiles(self.assets), self.data)
            return {bank: names.group_name(bank) or f'Chapter record {bank}'
                    for bank in range(16) if self.assets.get(f'mpkh{bank}.dat')}
        except (ValueError, IndexError, KeyError, UnpackError):
            return {bank: f'Chapter record {bank}' for bank in range(16) if self.assets.get(f'mpkh{bank}.dat')}

    def chapter(self, bank):
        return self.chapters.get(bank) or f'Chapter record {bank}'

    @cached_property
    def scenarios(self):
        from ..boot.scenario import parse_scenario_android
        return {row['index']: row for row in parse_scenario_android(self.data.boot)} if self.data.available() else {}

    # ----------------------------------------------------------- maps ---
    @cached_property
    def map_indices(self):
        return self.indices(0)

    def indices(self, bank):
        """{map id: (pack file, offset, size)} of one chapter."""
        if bank not in self._indices:
            found = self._indices[bank] = {}
            index = self.assets.get(f'mpkh{bank}.dat')
            if index:
                for pack, entries in enumerate(parse_mpkh_index(index)):
                    for map_id, offset, size in entries:
                        found.setdefault(map_id, (f'mpk{bank}_{pack}.dat', offset, size))
        return self._indices[bank]

    @cached_property
    def map_range(self):
        constants = self.assets.get('field_constant.dat')
        return unpack_from('>hh', constants, 0x89) if constants and len(constants) >= 0x8d else (0, 9999)

    def map_record(self, map_id, bank=0):
        return self._map_record(map_id, bank)

    def _map_bytes(self, map_id, bank):
        if map_id not in self.indices(bank):
            return None
        name, offset, size = self.indices(bank)[map_id]
        pack = self._pack(name)
        return pack[offset:offset + size] if pack is not None and 0 <= offset <= len(pack) - size else None

    def map_view(self, map_id, bank=0):
        """:class:`MapView` of a map, or None."""
        from ..maps.linking import android_preview_map
        raw = self._map_bytes(map_id, bank)
        parsed = android_preview_map(raw) if raw else None
        if parsed is None:
            return None
        return MapView(parsed, parse_android_map_engine(raw), lambda mc, variant: self.assets.image(f'mc{mc}_{variant}')
                       or self.assets.image(f'mc{mc}_0'))

    def _read_map(self, map_id, bank):
        raw = self._map_bytes(map_id, bank)
        if raw is None:
            return None
        parsed = parse_android_map_engine(raw)
        if not parsed or min(parsed['w'], parsed['h'], parsed['n_layers']) <= 0:
            return None
        name_id = unpack_from('>h', raw, 6)[0]
        spawn = tuple(parsed['spawn_' + k] for k in ('layer', 'x', 'y', 'dir'))
        low, high = self.map_range
        return MapRecord(map_id, name_id, parsed['w'], parsed['h'], parsed['n_layers'], spawn, low <= map_id <= high)

    def map_label(self, map_id, name_id=None, bank=0):
        name = self.map_name(name_id)
        if not name:
            record = self.map_record(map_id, bank)
            name = self.map_name(record.name_id if record else None)
        if not name and map_id == 1:
            name = 'World Map'
        return f'{name}  [#{map_id}]' if name else f'Map #{map_id}'

    @cached_property
    def map_choices(self):
        return self.choices(0)

    def choices(self, bank):
        """((map id, label), ...) of the maps of a chapter that a save can stand on."""
        if bank not in self._choices:
            low, high = self.map_range
            index = self.indices(bank)
            self._choices[bank] = tuple(sorted(
                (map_id, self.map_label(map_id, record.name_id, bank))
                for map_id in sorted(index, key=lambda k: (index[k][0], k))
                if low <= map_id <= high and (record := self.map_record(map_id, bank))))
        return self._choices[bank]
