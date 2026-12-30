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

## JSON Feed

Omit `templates.feeds.json` to generate `blog/feed.json` using
[JSON Feed 1.1](https://www.jsonfeed.org/version/1.1/). If you already have a
custom JSON template, keep its filename in the configuration to continue
using it unchanged. The RSS template is still required.

The feed title defaults to the site's domain. You can supply a title,
language and authors under `site.data`:

```yaml
site:
  url: https://example.org/notes/
  data:
    title: Field notes
    language: en
    authors:
      - name: Ada
        url: https://example.org/about/
```

Posts can override `authors` and `language` in their front matter. As with RSS,
`feed: false` excludes a post from the feed.

## To do

- [ ] Add "clear all" functionality on regenerate
- [ ] Update config?
- [ ] Add debug section
- [ ] Compute time per page, etc.
