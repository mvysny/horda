# The gate green on Ubuntu, in CI and natively

CI's `check-ubuntu` job runs `bin/check` in `ubuntu:26.04` from Ubuntu's own packages, beside
Fedora's job (`design/testing.md`). Its first run, on PR #17, failed four tests that pass natively on
an Ubuntu 26.04 desktop and in Fedora's container. Until they pass, the job has
`continue-on-error: true` in `.github/workflows/ci.yml`; graduating this idea takes it out.

- **The tabs' icons**, `test_the_tabs_icons_are_in_the_colour_of_the_text`: no icon at all. The
  image lacked `qt6-svg-plugins`, which draws Adwaita's SVG icons and which apt brings only as a
  recommendation; the job installs it now. To be seen on its next run.
- `Q_titles`: `test_the_title_goes_in_the_tab_as_text_and_a_bell_marks_it` (qtermwidget) and
  `test_the_title_that_a_program_sets_takes_the_place_of_the_folders_name`: the title that `printf
  '\033]2;…\007'` sets in the terminal never reaches the tab. What differs from the desktop: root,
  `LANG=C.UTF-8`, no fonts but `fonts-dejavu-mono`, no recommended packages.
- `Q_font`: `test_every_terminal_has_the_font_that_the_user_picks`: after "dejavu" typed into the
  preferences' font list, the terminal never says `DejaVu Sans Mono 11`. GNOME's default there is
  `Ubuntu Sans Mono 11`, which the image hasn't got.
- `Q_flaky_digits`: natively on Ubuntu,
  `test_alt_and_a_digit_go_to_the_folder_that_has_it_and_open_it_if_it_has_no_tabs` failed in 2 of
  4 full runs, waiting for the terminal that comes back after the window opens again; never alone,
  nor with its own file, nor in Fedora's container, nor in CI.

To reproduce: an `ubuntu:26.04` container with the job's packages and steps, run as `design/testing.md`'s
"In a container of CI's Fedora" says, and the job's log (`gh run view --job <id> --log-failed`).
