"""
run_tests.py
------------
Tests search.py on compound Arabic sentences.
Checks that the output contains the key concept IDs — order doesn't matter.

Usage: python run_tests.py
"""

import json
import sys
sys.stdout.reconfigure(encoding='utf-8')

from search import translate_sentence

with open("test_cases.json", "r", encoding="utf-8") as f:
    tests = json.load(f)

with open("sshi_metadata_try1.json", "r", encoding="utf-8") as f:
    data = json.load(f)
id_to_word = {item["id"]: item["wordAr"] for item in data}

passed   = 0
failed   = 0
failures = []

print("=" * 60)
print("Running tests...")
print("=" * 60)

for i, test in enumerate(tests):
    inp          = test["input"]
    must_ids     = test.get("must_contain_ids", [])
    note         = test.get("note", "")
    concepts     = test.get("must_contain_concepts", [])

    try:
        results, not_found = translate_sentence(inp)
        got_ids  = [r["id"]   for r in results]
        got_words = [r["word"] for r in results]

        # Pass if at least half of must_contain_ids are present
        hits      = [mid for mid in must_ids if mid in got_ids]
        threshold = max(1, len(must_ids) * 0.5)
        ok        = len(hits) >= threshold

        if ok:
            passed += 1
            missing = [mid for mid in must_ids if mid not in got_ids]
            if missing:
                missing_words = [id_to_word.get(m, str(m)) for m in missing]
                print(f"  ✓ [{i+1:02d}] {inp}")
                print(f"       partial — missing: {missing_words}")
            else:
                print(f"  ✓ [{i+1:02d}] {inp}")
        else:
            failed += 1
            missing       = [mid for mid in must_ids if mid not in got_ids]
            missing_words = [id_to_word.get(m, str(m)) for m in missing]
            failures.append({
                "id":       i + 1,
                "input":    inp,
                "note":     note,
                "concepts": concepts,
                "expected": must_ids,
                "got_ids":  got_ids,
                "got_words": got_words,
                "missing":  missing_words
            })
            print(f"  ✗ [{i+1:02d}] {inp}")
            print(f"       missing: {missing_words}")
            print(f"       got:     {got_words[:6]}")

    except Exception as e:
        failed += 1
        failures.append({"id": i+1, "input": inp, "note": note, "error": str(e)})
        print(f"  ✗ [{i+1:02d}] {inp} — ERROR: {e}")

total    = len(tests)
accuracy = passed / total * 100

print("\n" + "=" * 60)
print(f"Results  : {passed}/{total} passed  ({accuracy:.1f}%)")
print(f"Failed   : {failed}")
print("=" * 60)

if failures:
    print("\nFailed cases summary:")
    for f in failures:
        if "error" in f:
            print(f"  [{f['id']:02d}] {f['input']} → ERROR: {f['error']}")
        else:
            print(f"  [{f['id']:02d}] {f['input']}")
            print(f"       concepts : {f['concepts']}")
            print(f"       missing  : {f['missing']}")
            print(f"       got      : {f['got_words'][:6]}")

# Save report
report = {
    "accuracy":  round(accuracy, 1),
    "passed":    passed,
    "failed":    failed,
    "total":     total,
    "failures":  failures
}
with open("test_results.json", "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=2)

print(f"\nSaved to test_results.json")
