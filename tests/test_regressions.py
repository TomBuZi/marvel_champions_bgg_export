import contextlib
import csv
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

import bgg_parser
import check_bgg_changes as checker


ROOT = Path(__file__).resolve().parents[1]


class ExportTests(unittest.TestCase):
    def test_repeated_aspects_and_sync_timestamp(self):
        comments = [
            'Hulk Aggression + Thor Aggression vs Rhino Standard - won',
            'Spider-Woman Justice Justice Leadership vs Rhino Standard - won',
            'Adam Warlock vs Rhino Standard - won',
        ]
        xml = '<plays total="3">' + ''.join(
            f'<play id="{3-i}" date="2026-09-01" quantity="1" '
            f'incomplete="0" nowinstats="0"><comments>{escape(comment)}</comments></play>'
            for i, comment in enumerate(comments)
        ) + '</plays>'
        response = Mock(text=xml)
        before = datetime.now(timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            previous = os.getcwd()
            try:
                os.chdir(tmp)
                with patch('requests.get', return_value=response), \
                        contextlib.redirect_stdout(io.StringIO()):
                    runpy.run_path(str(ROOT / 'BGG_Export.py'), run_name='__main__')
                with open('heroes_aspects.csv', encoding='utf-8', newline='') as f:
                    aspects = {(r['Hero'], r['Aspect']): int(r['Count'])
                               for r in csv.DictReader(f, delimiter=';')}
                self.assertEqual(aspects, {
                    ('Hulk', 'Aggression'): 1,
                    ('Thor', 'Aggression'): 1,
                    ('Spider-Woman', 'Justice'): 1,
                    ('Spider-Woman', 'Leadership'): 1,
                    **{('Adam Warlock', a): 1 for a in
                       ['Aggression', 'Justice', 'Leadership', 'Protection']},
                })
                state = json.loads(Path('bgg_state.json').read_text(encoding='utf-8'))
                timestamp = datetime.fromisoformat(state['last_full_sync'])
                self.assertGreaterEqual(timestamp, before)
                self.assertLessEqual(timestamp, datetime.now(timezone.utc))
                self.assertEqual(state['total'], 3)
                self.assertEqual(state['last_play_id'], '3')
            finally:
                os.chdir(previous)

    def _export_campaigns(self, plays):
        """Führt den Export mit (Datum, Kommentar)-Partien aus und liefert die Kampagnen-Zeilen."""
        n = len(plays)
        xml = f'<plays total="{n}">' + ''.join(
            f'<play id="{n - i}" date="{date}" quantity="1" incomplete="0" nowinstats="0">'
            f'<comments>{escape(comment)}</comments></play>'
            for i, (date, comment) in enumerate(plays)
        ) + '</plays>'
        with tempfile.TemporaryDirectory() as tmp:
            previous = os.getcwd()
            try:
                os.chdir(tmp)
                with patch('requests.get', return_value=Mock(text=xml)), \
                        contextlib.redirect_stdout(io.StringIO()):
                    runpy.run_path(str(ROOT / 'BGG_Export.py'), run_name='__main__')
                with open('marvel_champions_campaigns.csv', encoding='utf-8', newline='') as f:
                    return list(csv.DictReader(f, delimiter=';'))
            finally:
                os.chdir(previous)

    def test_campaign_gap_limit_matches_in_progress_limit(self):
        # Letzte Partie im Datensatz: 2026-12-21
        plays = [
            # 80 Tage Abstand → ein laufender Versuch
            ('2026-10-02', 'Jessica Jones Justice vs Black Widow Campaign - won'),
            ('2026-12-21', 'Jessica Jones Justice vs Batroc Campaign - won'),
            # genau 90 Tage → gehört noch zusammen
            ('2026-09-22', 'Hulk Aggression vs Black Widow Campaign - won'),
            ('2026-12-21', 'Hulk Aggression vs Batroc Campaign - won'),
            # 91 Tage → getrennt; die späte Partie startet keinen neuen Versuch
            ('2026-09-20', 'Thor Aggression vs Black Widow Campaign - won'),
            ('2026-09-21', 'Thor Aggression vs Batroc Campaign - won'),
            ('2026-12-21', 'Thor Aggression vs M.O.D.O.K. Campaign - won'),
            # Pool-Kampagne, 80 Tage → ein laufender Versuch
            ('2026-10-02', 'Iron Man Aggression vs The Getaway Campaign - won'),
            ('2026-12-21', 'Iron Man Aggression vs Protection Racket Campaign - won'),
        ]
        attempts = sorted((r['campaign'], r['heroes'], r['status'], r['play_count'])
                          for r in self._export_campaigns(plays))
        self.assertEqual(attempts, [
            ('Agents of S.H.I.E.L.D.', 'Hulk', 'in_progress', '2'),
            ('Agents of S.H.I.E.L.D.', 'Jessica Jones', 'in_progress', '2'),
            ('Agents of S.H.I.E.L.D.', 'Thor', 'abandoned', '2'),
            ('Fear no Evil', 'Iron Man', 'in_progress', '2'),
        ])

    def test_campaign_visibility_depends_on_status(self):
        # Letzte Partie im Datensatz: 2026-09-01 → Januar-Versuche sind abgebrochen,
        # Ende-August-Versuche laufen noch (<= 90 Tage).
        plays = [
            # abgebrochen, markiert, nur 1 Szenario → fehlt
            ('2026-01-01', 'Hulk Aggression vs Crossbones Campaign - won'),
            # abgebrochen, unmarkiert, 3 Szenarien → fehlt (früher: Hälfte-Regel)
            ('2026-01-01', 'Thor Aggression vs Crossbones - won'),
            ('2026-01-02', 'Thor Aggression vs Absorbing Man - won'),
            ('2026-01-03', 'Thor Aggression vs Taskmaster - lost'),
            # abgebrochen, markiert, 2 Szenarien → sichtbar
            ('2026-01-01', 'Captain Marvel Leadership vs Crossbones Campaign - won'),
            ('2026-01-02', 'Captain Marvel Leadership vs Absorbing Man Campaign - lost'),
            # laufend, markiert, 1 Partie → sichtbar
            ('2026-09-01', 'Iron Man Aggression vs Crossbones Campaign - won'),
            # laufend, unmarkiert, 2 Szenarien → sichtbar
            ('2026-08-30', 'Tigra Aggression vs Crossbones - won'),
            ('2026-08-31', 'Tigra Aggression vs Absorbing Man - lost'),
            # laufend, unmarkiert, zweimal das erste Szenario → fehlt
            ('2026-08-30', 'Spider-Woman Justice vs Crossbones - lost'),
            ('2026-08-31', 'Spider-Woman Justice vs Crossbones - won'),
            # abgeschlossen, unmarkiert → sichtbar
            ('2026-02-01', 'Adam Warlock vs Magog - won'),
            ('2026-02-01', 'Adam Warlock vs Spiral - won'),
            ('2026-02-02', 'Adam Warlock vs Mojo - won'),
        ]
        attempts = {(r['campaign'], r['heroes'], r['status'])
                    for r in self._export_campaigns(plays)}
        self.assertEqual(attempts, {
            ('The Rise of Red Skull', 'Captain Marvel', 'abandoned'),
            ('The Rise of Red Skull', 'Iron Man', 'in_progress'),
            ('The Rise of Red Skull', 'Tigra', 'in_progress'),
            ('Mojo Mania', 'Adam Warlock', 'completed'),
        })


class ChangeCheckTests(unittest.TestCase):
    def test_sync_interval_and_legacy_states(self):
        now = datetime(2026, 9, 12, tzinfo=timezone.utc)
        for age, expected in [(timedelta(hours=23, minutes=59), False),
                              (timedelta(hours=24), True),
                              (timedelta(days=2), True),
                              (timedelta(seconds=-1), True)]:
            with self.subTest(age=age):
                self.assertEqual(checker.full_sync_due(
                    {'last_full_sync': (now - age).isoformat()}, now), expected)
        for state in [{}, {'last_full_sync': None}, {'last_full_sync': 'bad'},
                      {'last_full_sync': '2026-09-12T00:00:00'}]:
            with self.subTest(state=state):
                self.assertTrue(checker.full_sync_due(state, now))

    def test_old_state_forces_refresh_without_page1(self):
        state = {'total': 1, 'last_play_id': '10',
                 'last_full_sync': (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()}
        with patch.object(checker, 'load_state', return_value=state), \
                patch.object(checker, 'fetch_page1') as fetch, \
                patch.object(checker, 'set_output') as output, \
                contextlib.redirect_stdout(io.StringIO()):
            checker.main()
        fetch.assert_not_called()
        output.assert_called_once_with('changed', 'true')

    def test_recent_state_still_checks_count_and_id(self):
        state = {'total': 1, 'last_play_id': '10',
                 'last_full_sync': datetime.now(timezone.utc).isoformat()}
        for total, play_id, expected in [(1, '10', 'false'), (2, '10', 'true'),
                                         (1, '11', 'true')]:
            with self.subTest(total=total, play_id=play_id), \
                    patch.object(checker, 'load_state', return_value=state), \
                    patch.object(checker, 'fetch_page1', return_value=
                                 f'<plays total="{total}"><play id="{play_id}"/></plays>'), \
                    patch.object(checker, 'set_output') as output, \
                    contextlib.redirect_stdout(io.StringIO()):
                checker.main()
                output.assert_called_once_with('changed', expected)


def _play(comment, players=()):
    """Eine <play>-Zeile wie von der BGG-API; players = [(userid, color), ...]."""
    players_xml = ''.join(f'<player userid="{uid}" color="{escape(color)}"/>' for uid, color in players)
    return ET.fromstring(
        '<play id="1" date="2026-09-01" quantity="1" length="0" incomplete="0" nowinstats="0">'
        f'<comments>{escape(comment)}</comments>'
        + (f'<players>{players_xml}</players>' if players else '') + '</play>')


class ExtractPlayDataTests(unittest.TestCase):
    def _hero(self, comment, players=()):
        hero = bgg_parser.extract_play_data(_play(comment, players))['hero']
        return [(e['canonical'], e['aspects']) for e in bgg_parser.assign_hero_aspects(hero)]

    def test_multiplayer_keeps_own_aspects_from_comment(self):
        # color nennt nur den Namen; früher wurde daraus 'Precon'
        self.assertEqual(self._hero(
            'Echo Protection Silk Protection vs Rhino - won',
            [('0', 'Silk'), ('250203', 'Echo')]), [('Echo', ['Protection'])])
        # Eigener Held steht hinten, Mitspieler davor
        self.assertEqual(self._hero(
            'Wonder Man Leadership Scarlet Witch Justice vs Dark Beast - won',
            [('0', 'Wonder Man'), ('250203', 'Scarlet Witch')]), [('Scarlet Witch', ['Justice'])])
        # Bloßer Name im Kommentar, kanonischer in color
        self.assertEqual(self._hero(
            'Black Panther Leadership Spider-Man Protection vs Rhino - won',
            [('250203', "Black Panther * T'Challa"), ('0', 'Spider-Man')]),
            [("Black Panther * T'Challa", ['Leadership'])])

    def test_solo_play_also_takes_heroes_from_color(self):
        # Zweihändig: beide Helden aus color, Aspekte aus dem Kommentar
        self.assertEqual(self._hero(
            'Hulk Aggression + Thor Justice vs Rhino - won', [('250203', 'Hulk / Thor')]),
            [('Hulk', ['Aggression']), ('Thor', ['Justice'])])
        # color ist maßgeblich: ein Held nur im Kommentar zählt nicht ...
        self.assertEqual(self._hero(
            'Hulk Aggression + Thor Justice vs Rhino - won', [('250203', 'Hulk')]),
            [('Hulk', ['Aggression'])])
        # ... und ein im Kommentar nicht erkannter Held zählt trotzdem (ohne Aspekt → Precon)
        self.assertEqual(self._hero('Ironman Justice vs Rhino - won', [('250203', 'Iron Man')]),
                         [('Iron Man', ['Precon'])])

    def test_hero_text_keeps_prefix_for_all_plays_tab(self):
        def hero(comment, players):
            return bgg_parser.extract_play_data(_play(comment, players))['hero']
        # Gleiche Helden in color und Kommentar → Text unverändert (inkl. Reihenfolge)
        self.assertEqual(hero('SCL 12-3 Game 1 Spider-Man Justice vs The Hood - lost',
                              [('250203', 'Spider-Man * Peter Parker')]),
                         'SCL 12-3 Game 1 Spider-Man Justice')
        self.assertEqual(hero('Ms. Marvel Justice She-Hulk Aggression vs Rhino - won',
                              [('250203', 'She-Hulk / Ms. Marvel')]),
                         'Ms. Marvel Justice She-Hulk Aggression')
        # Mitspieler gefiltert → Vorsatz bleibt
        self.assertEqual(hero('SCL 1-1 Game 1 Echo Protection Silk Protection vs Rhino - won',
                              [('0', 'Silk'), ('250203', 'Echo')]),
                         'SCL 1-1 Game 1 Echo Protection')

    def test_counts_people_at_the_table(self):
        def count(players):
            return bgg_parser.extract_play_data(_play('Hulk & Thor vs Rhino - won', players))['players']
        me, other = (bgg_parser.MY_USERID, 'Hulk'), ('999', 'Thor')
        self.assertEqual([count([]), count([me]), count([me, other])], [1, 1, 2])

    def test_falls_back_to_comment_without_usable_color(self):
        # Eigener Held fehlt im Kommentar → color bleibt (Aspekt aus color)
        self.assertEqual(self._hero(
            'Silk Protection vs Rhino - won',
            [('0', 'Silk'), ('250203', 'Echo Justice')]), [('Echo', ['Justice'])])
        # Leeres color → ganzer Heldenteil des Kommentars
        self.assertEqual(self._hero(
            'Echo Protection Silk Justice vs Rhino - won',
            [('0', 'Silk'), ('250203', '')]),
            [('Echo', ['Protection']), ('Silk', ['Justice'])])
        # Kein <players>-Block / eigener Player fehlt → Kommentar
        self.assertEqual(self._hero('Hulk Aggression vs Rhino - won'), [('Hulk', ['Aggression'])])
        self.assertEqual(self._hero('Hulk Aggression vs Rhino - won', [('0', 'Thor')]),
                         [('Hulk', ['Aggression'])])


class ParsePlayTests(unittest.TestCase):
    def test_multiplayer_marks_own_hero_and_adds_missing_teammates(self):
        parsed = bgg_parser.parse_play(_play(
            'Echo Protection Silk Protection vs Rhino Bomb Scare Expert Campaign - won',
            [('0', 'Silk'), ('250203', 'Echo'), ('0', 'Wolverine')]))
        self.assertEqual([(h['hero'], h['aspects'], h['is_mine']) for h in parsed['heroes']],
                         [('Echo', ['Protection'], True), ('Silk', ['Protection'], False),
                          ('Wolverine', [], False)])
        self.assertEqual(parsed['scenario'], 'Rhino')
        self.assertEqual(parsed['modulars'], ['Bomb Scare', 'Expert', 'Standard'])
        self.assertEqual((parsed['difficulty'], parsed['result'], parsed['is_campaign']),
                         ('Expert', 'win', True))
        self.assertEqual(parsed['problems'], [])

    def test_solo_heroes_are_all_mine_and_problems_are_reported(self):
        parsed = bgg_parser.parse_play(_play('Hulk Aggression + Thor Ally vs Nobody - lost',
                                             [('250203', '')]))
        self.assertEqual([(h['hero'], h['aspects'], h['is_mine']) for h in parsed['heroes']],
                         [('Hulk', ['Aggression'], True), ('Thor', ['Precon'], True)])
        self.assertIsNone(parsed['scenario'])
        self.assertEqual(parsed['result'], 'loss')
        self.assertIn("Aspekt nicht erkannt: 'ally'", parsed['problems'])
        self.assertIn("Szenario nicht erkannt: 'Nobody'", parsed['problems'])


if __name__ == '__main__':
    unittest.main()
