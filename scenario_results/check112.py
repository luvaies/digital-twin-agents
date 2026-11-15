 #!/usr/bin/env python3
import re, sys, collections
call_re = re.compile(sys.argv[1])
caller_re = re.compile(r'\[EmergencyAPI\] CALLER\b')
tot = collections.Counter()
for path in sys.argv[2:]:
    events = []
    for line in open(path, encoding='utf-8', errors='replace'):
        if caller_re.search(line): events.append('C')
        elif call_re.search(line): events.append('K')
    seq = ''.join(events)
    ok = len(seq) % 2 == 0 and all(seq[i] == 'C' and seq[i+1] == 'K' for i in range(0, len(seq), 2))
    run = re.search(r'(run\d+)', path).group(1)
    tot[run] += seq.count('K')
    print(f'{path.split("/")[-1]:55s} llamadas={seq.count("K")} caller={seq.count("C")} orden_ok={ok}')
print('TOTAL llamadas por ejecución:', dict(tot))
