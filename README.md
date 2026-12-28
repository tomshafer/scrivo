# Scrivo: My Personal Website Generator

```
$ ./bin/dev.sh
2020-06-21 14:10:52,933 symlink_directory() finished in 0.005 sec
2020-06-21 14:10:52,934 find_pages() finished in 0.001 sec
2020-06-21 14:10:53,340 fetch_pages() finished in 0.407 sec
2020-06-21 14:10:53,770 page_similarities() finished in 0.430 sec
2020-06-21 14:10:53,796 render_markdown_pages() finished in 0.025 sec
2020-06-21 14:10:53,810 Rendered index page in 0.014 s
2020-06-21 14:10:53,903 Rendered archive pages in 0.093 s
2020-06-21 14:10:53,911 Rendered tags pages in 0.008 s
2020-06-21 14:10:53,922 Rendered feeds in 0.011 s
2020-06-21 14:10:53,923 compile_site() finished in 0.995 sec
```

## Parallel Markdown parsing

Use `-j` or `--jobs` to parse Markdown in multiple processes on larger sites.

```sh
python -m scrivo -c config.yml --jobs 4
```

The default is one process. Worker startup and data transfer can make small
builds slower. Use `-v` to compare `fetch_pages()` and `compile_site()` timings
on your site. Page similarity, templates and feeds still run in the main process.

When calling `compile_site(..., jobs=4)` from a script, put the call inside an
`if __name__ == "__main__":` guard so new processes can safely import the script.

## To do

- [ ] Add "clear all" functionality on regenerate
- [ ] Update config?
- [ ] Add debug section
- [ ] Compute time per page, etc.
