"""Official FOMC policy-decision dates, not strategy-only meeting dates."""

# Fed calendar plus revised 2027 schedule published 2026-11-12:
# https://www.federalreserve.gov/newsevents/pressreleases/monetary20261112a.htm
# October 26-27, 2027 is a strategy meeting with no policy decision;
# November 16-17 replaces the previously announced December meeting.
FOMC_DATES = [
    '2025-01-29', '2025-03-19', '2025-05-07', '2025-06-18', '2025-07-30',
    '2025-09-17', '2025-10-29', '2025-12-10',
    '2026-01-28', '2026-03-18', '2026-04-29', '2026-06-17', '2026-07-29',
    '2026-09-16', '2026-10-28', '2026-12-09',
    '2027-01-27', '2027-03-17', '2027-04-28', '2027-06-09', '2027-07-28',
    '2027-09-15', '2027-11-17', '2028-01-26',
]
