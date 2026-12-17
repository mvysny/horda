# The gate green on Ubuntu, natively too

CI's `check-ubuntu` job runs `bin/check` in `ubuntu:26.04` from Ubuntu's own packages, beside
Fedora's job (`design/testing.md`), and passes. What is left is native:

- `Q_flaky_digits`: natively on Ubuntu,
  `test_alt_and_a_digit_go_to_the_folder_that_has_it_and_open_it_if_it_has_no_tabs` failed in 2 of
  4 full runs, waiting for the terminal that comes back after the window opens again; never alone,
  nor with its own file, nor in Fedora's container, nor in CI. On 2026-12-17 a full native run
  passed, the terminal back 0.19 s after the window opened: what the window shows when it fails is
  still unseen. To catch it, log the tab order as the test waits, in a copy of the checkout.
