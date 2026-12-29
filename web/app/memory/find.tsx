import { Button } from "@/components/ui/button";
import { Choice } from "@/components/ui/choice";
import { SearchField } from "@/components/search-field";
import { Label } from "@/components/ui/label";
import { useWords } from "@/lib/words";
import { JOURNAL } from "@/lib/words/pages";

/** What the reader looks for. An empty value is no filter. */
export type Search = { words: string; kind: string; in_use: string };
export const NO_SEARCH: Search = { words: "", kind: "", in_use: "" };

const KINDS = [
  ["", "Pages of every kind"],
  ["semantic", "What you think"],
  ["episodic", "What happened while you read"],
  ["preference", "How you like your answers"],
];
const USES = [
  ["", "In use and not in use"],
  ["true", "In use"],
  ["false", "Not in use"],
];

/** The words and the filters of a search in the journal. The filters come with the first words. */
export function Find({
  search,
  books,
  book,
  searching,
  onSearch,
  onBook,
}: {
  search: Search;
  books: Map<string, string>;
  book: string;
  searching: boolean;
  onSearch: (search: Search) => void;
  onBook: (book: string) => void;
}) {
  const { t, lang } = useWords(JOURNAL);
  return (
    <search lang={lang} className="mb-8 block max-w-[40rem] space-y-3">
      <SearchField
        label={t.find}
        value={search.words}
        onChange={(words) => onSearch({ ...search, words: words.slice(0, 100) })}
      />
      <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
        {books.size > 1 && (
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <Label htmlFor="journal-book">{t.pagesAbout}</Label>
            <Choice
              id="journal-book"
              value={book}
              options={[["", t.everyBook], ...books]}
              onChange={onBook}
            />
          </div>
        )}
        {searching && (
          <>
            <Choice
              label="Kind of page"
              value={search.kind}
              options={KINDS}
              onChange={(kind) => onSearch({ ...search, kind })}
            />
            <Choice
              label="In use or not"
              value={search.in_use}
              options={USES}
              onChange={(in_use) => onSearch({ ...search, in_use })}
            />
            <Button
              variant="ghost"
              onClick={() => {
                onSearch(NO_SEARCH);
                onBook("");
              }}
            >
              {t.clear}
            </Button>
          </>
        )}
      </div>
    </search>
  );
}
