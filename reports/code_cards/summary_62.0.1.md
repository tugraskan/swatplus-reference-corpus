# Code cards: SWAT+ 62.0.1

Facts: {'facts': 'swatplus-62.0.1-facts.json', 'rhs_source_fingerprint': 'f29f8ec3122f835aa962b2a5969130ee', 'rhs_parser_commit': '8ce34551a40554f887dacfa5af973fa1b7320460'}

## Counts
- Assignments in the code: 21929 (5792 in read/write/print/allocate routines, skipped; 1392 in routines that only combine whole output records, skipped)
- Assignments doing arithmetic, in modelling routines: 4389 in 287 routines
- Cards: 6426 in 312 routines
- By type: result / adding: 982, result / math: 2845, step / adding: 568, step / math: 2031 (result = a value that leaves the routine's working; step = a working value a later line uses; math = *, /, ** or a function; adding = only + and - of two or more values)
- Cards whose whole chain became one expression that evaluates: 6180
- Cards that call a SWAT+ function (cannot be evaluated alone): 173
- Cards with a name defined more than once earlier in the routine (branches; nearest one used): 2489
- Cards in routines the GitBook map mentions: 2632 (109 routines); in routines it never mentions: 3794 (203 routines)
- Cards within 3 lines of a mapped GitBook equation (map uses 62.0.0 line numbers): 990
