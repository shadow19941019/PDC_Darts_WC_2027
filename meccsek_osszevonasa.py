"""Ellenőrzés: python meccsek_osszevonasa.py. Mentéshez: --apply."""
import argparse
import os
import re
from collections import defaultdict


def merge_matches(cursor, apply):
    cursor.execute(
        'SELECT id, external_id, player1, player2, round_name, '
        'winner, most_180, highest_checkout FROM "match" ORDER BY id'
    )
    matches = {row[1]: row for row in cursor.fetchall()}
    cursor.execute(
        'SELECT id, user_id, match_id, winner, most_180, highest_checkout '
        'FROM prediction ORDER BY id'
    )
    predictions = defaultdict(dict)
    for row in cursor.fetchall():
        predictions[row[2]][row[1]] = row

    moves, redundant_tips, duplicates, conflicts = [], [], [], []
    for key, duplicate in matches.items():
        number = re.fullmatch(r'([1-9][0-9]*)\.0', key)
        if not number:
            continue
        original = matches.get(number[1])
        if original is None:
            conflicts.append(f'{key}: hiányzik az eredeti meccs.')
            continue
        if original[2:5] != duplicate[2:5]:
            conflicts.append(f'{key}: eltér a párosítás, a sorrend vagy a forduló.')
            continue
        if any(b is not None and a != b for a, b in zip(original[5:], duplicate[5:])):
            conflicts.append(f'{key}: ellenőrizd a két példány eredményét.')
            continue
        duplicates.append((duplicate[0],))
        for user_id, tip in predictions[duplicate[0]].items():
            saved = predictions[original[0]].get(user_id)
            if saved is None:
                moves.append((original[0], tip[0]))
            elif saved[3:] == tip[3:]:
                redundant_tips.append((tip[0],))
            else:
                conflicts.append(f'{key}: eltérő tippek, játékosazonosító {user_id}, '
                                 f'tippazonosítók {saved[0]} és {tip[0]}.')

    if conflicts:
        raise ValueError('\n'.join(conflicts))
    print(f'Másodpéldány: {len(duplicates)} | Áthelyezendő tipp: {len(moves)} | '
          f'Azonos kettős tipp: {len(redundant_tips)}')
    if apply:
        for query, records in [
            ('UPDATE prediction SET match_id = %s WHERE id = %s', moves),
            ('DELETE FROM prediction WHERE id = %s', redundant_tips),
            ('DELETE FROM "match" WHERE id = %s', duplicates),
        ]:
            if records:
                cursor.executemany(query, records)


def main():
    import psycopg

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    url = os.environ.get('DATABASE_URL', '')
    if not url.startswith(('postgres://', 'postgresql://', 'postgresql+psycopg://')):
        raise SystemExit('A web szolgáltatás PostgreSQL DATABASE_URL beállítása szükséges.')
    url = url.replace('postgresql+psycopg://', 'postgresql://', 1)
    try:
        with psycopg.connect(url) as conn, conn.cursor() as cursor:
            if args.apply:
                cursor.execute("SET LOCAL lock_timeout = '5s'")
                cursor.execute('LOCK TABLE "match", prediction IN SHARE ROW EXCLUSIVE MODE')
            else:
                cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            merge_matches(cursor, args.apply)
    except ValueError as exc:
        raise SystemExit(f'Ütközés, semmi sem módosult.\n{exc}') from None
    print('Összevonás kész.' if args.apply else 'Előnézet kész. Nem történt módosítás.')


if __name__ == '__main__':
    main()
