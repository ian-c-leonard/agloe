# Starter WANTs

Every traveling PERSON starts with a few WANTs for basic needs ([foundation C8](foundation.md)). Agloe never adds them to a FILE. The command `agloe starters FILE --time-zone ZONE` prints them as records that fit the TRIP, and an agent adds those that fit, with the PERSON. Each is then an ordinary WANT, which anybody can change or drop. [Decision 0013](../docs/decisions/0013-starter-wants-are-records-that-a-command-prints.md) says why.

## The set

| WANT | Its id | What it asks | For each holder |
|---|---|---|---|
| a bed each night | `bed-each-night` | each day, from 15:00 until 06:00 | a like |
| sleep each night | `sleep-each-night` | more time in what SATISFIES a bed each night is better, each day from 15:00 until 06:00, where 6 hours are too little and 8 are fine | a like |
| breakfast each day | `breakfast-each-day` | each day, from 06:00 until 11:00 | a like |
| lunch each day | `lunch-each-day` | each day, from 11:00 until 15:00 | a like |
| dinner each day | `dinner-each-day` | each day, from 17:00 until 22:00 | a like |
| staying together | `staying-together` | to be apart from each other PERSON as few times as can be, in every OPTION | a like |
| getting back to a PLACE | `back-to-` and the PLACE's id | the TRIP ends at the PLACE | a must |

A bed each night ranks highest. Staying together ranks above what each PERSON only mildly likes and below what they care about a lot, and each PERSON can move it. So the group sticks together for a mild like, and splits where one PERSON dreads what the others want. Being apart where no plan that works can keep them together costs nothing. The foundation also names rest, which the format cannot say yet, so the set leaves it out.

## How the command fits them to a TRIP

The holders of a bed each night, of sleep each night and of each meal are the PERSONs of the FILE, in its order. Each of these WANTs is one for each day, with its stretch on the clocks of the time zone that the command is given: the clocks by which the PERSONs count their days, where they spend their nights. Where they spend nights far apart in time, the agent keeps one such WANT for each stretch of the trip, with the clocks of that stretch, and names its first and its last day. Sleep each night is a preference for more time in the OPTIONs that SATISFY a bed each night, over the same stretch of each day: the WANT that the command prints, or the FILE's WANT with its id where the FILE has one. Six hours a night are too little and eight are fine: the agent asks each PERSON for their own. A WANT for each day needs a DECISION about when the TRIP starts and one about when it ends. Where the FILE lacks either, the command prints none of these WANTs, and says so.

Staying together is one WANT to be together, about every OPTION, that names every PERSON of the FILE and that each of them likes. It is for two PERSONs or more: a FILE with one PERSON gets none. Where the agent knows of things that some of the PERSONs want to do together, or apart, such as the big days out, it writes each as a WANT of its own, a must or a like, about the WANT for those things.

There is one WANT for getting back to each PLACE that a FACT says PERSONs start from, in the FILE's order of PLACEs. It ends the TRIP at that PLACE, and it is a must for each PERSON who starts there, in the FILE's order. Its name is "getting back to" and the PLACE's name. A PERSON who holds a WANT about where the TRIP ends, as a must or a like, already says where they end it, and the command leaves them out. For each PERSON whom it leaves out, and each whom no FACT starts anywhere, the command says so.

For each PERSON who would hold a bed each night, the command prints a ranking with it first, and then the PERSON's ranking in the FILE as it is, so that the ranking in the FILE is replaced by it and keeps its id. A PERSON with no ranking gets one whose id is their own id and `-ranks`. Sleep, the meals, staying together and getting back are left for the PERSON to rank: the agent asks where each goes.

The command leaves out a starter WANT where the FILE already has a WANT with its id, and says so. For a meal or a bed it also recognizes a unique daily WANT with the same name, hours, time zone, date limits and holders who like it. The suggestion names the match so the agent can check it with the travelers. Matching hours alone say nothing about what the WANT means. Where Jo has already ranked a bed each night under the id `bed`, the command offers sleep based on `bed` and leaves Jo’s ranking alone. Where another record has that id, the WANT takes the first id free of the id with `-2`, `-3` and so on after it, and so does a new ranking.

The command reads the FILE as `agloe check` does, and never writes it. In words, it says what each WANT asks and who holds it, with the record on the line after it, as JSON. With `--json`, it prints `{"wants": [...], "rankings": [...], "not_yet": [...]}`: the WANTs, the rankings and, in words, what it leaves out and why. It ends with 0, and with 2 when the FILE could not be read or the time zone is not one of the time-zone database.
