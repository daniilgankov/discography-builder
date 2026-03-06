# discography-builder

A naive discography organizer. It recursively searches a directory for MP3
files and copies them in such tree that is easy to navigate through on very
simple media players (like car media without rich navigation).

Usage:

```text
./main.py <src_dir> <dest_dir>
```

The resulting tree has this form:

```text
<dest_dir>/
  <artist> - <year> - <album>/
    <number> - <track>
    <number> - <track>
  <artist> - <year> - <album>/
```

MP3s must have the described frames available in ID3. Only ID3v2.3 is
supported. If any of the frame is empty, the file is skipped.

Due to non-standard frame values (e.g. multiple artists in one `TPE1` frame),
the only transformation which is done on them is the removal of a set of
forbidden characters (FAT32 ones by default, may be changed with
`--forbidden-chars` option). Other transformations must be done externally.

Numbers are prefixed with leading zeros for correct alphabetical ordering.

The separator `-` may be changed with `--separator` option.

## References

- <https://id3.org/id3v2.3.0>
