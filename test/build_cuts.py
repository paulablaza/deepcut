import json

# Load transcript
with open('transcript.json') as f:
    data = json.load(f)

words = data['results']['channels'][0]['alternatives'][0]['words']

# Build cuts
cuts = []

# Gap cuts (> 0.8s)
for i in range(1, len(words)):
    gap = words[i]['start'] - words[i-1]['end']
    if gap > 0.8:
        cuts.append({
            'start': words[i-1]['end'] + 0.15,
            'end': words[i]['start'] - 0.15,
            'type': 'gap',
            'reason': f'{gap:.2f}s gap after "{words[i-1]["word"]}"'
        })

# Sort cuts by start time
cuts.sort(key=lambda x: x['start'])

# Build keeps (inverse of cuts)
keeps = []
current_pos = 0

for cut in cuts:
    if cut['start'] > current_pos:
        keeps.append({
            'start': current_pos,
            'end': cut['start']
        })
    current_pos = cut['end']

# Add final keep segment
if current_pos < words[-1]['end']:
    keeps.append({
        'start': current_pos,
        'end': words[-1]['end']
    })

# Merge tiny keeps (< 0.35s) with adjacent
merged_keeps = []
for i, keep in enumerate(keeps):
    duration = keep['end'] - keep['start']
    if duration < 0.35 and merged_keeps:
        # Extend previous keep
        merged_keeps[-1]['end'] = keep['end']
    else:
        merged_keeps.append(keep)

# Save results
with open('cuts.json', 'w') as f:
    json.dump(cuts, f, indent=2)

with open('keeps.json', 'w') as f:
    json.dump(merged_keeps, f, indent=2)

print(f"Found {len(cuts)} cuts:")
for cut in cuts:
    print(f"  {cut['start']:.2f}-{cut['end']:.2f}: {cut['reason']}")

print(f"\n{len(merged_keeps)} keep segments:")
for i, keep in enumerate(merged_keeps):
    dur = keep['end'] - keep['start']
    print(f"  seg_{i:03d}: {keep['start']:.2f}-{keep['end']:.2f} ({dur:.2f}s)")

total_keep = sum(k['end'] - k['start'] for k in merged_keeps)
print(f"\nOriginal: {words[-1]['end']:.2f}s")
print(f"Keeping: {total_keep:.2f}s")
print(f"Cut: {words[-1]['end'] - total_keep:.2f}s ({((words[-1]['end'] - total_keep) / words[-1]['end'] * 100):.1f}%)")
