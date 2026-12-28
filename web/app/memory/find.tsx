import { Button } from "@/components/ui/button";
import { FIELD, Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";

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
  ["", "In use and set aside"],
  ["true", "In use"],
  ["false", "Set aside"],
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
  return (
    <search className="mb-10 block max-w-[40rem] space-y-4">
      <Input
        type="search"
        value={search.words}
        maxLength={100}
        aria-label="Find words in your journal"
        placeholder="Find words in your journal"
        onChange={(event) => onSearch({ ...search, words: event.target.value })}
      />
      <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
        {books.size > 1 && (
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <Label htmlFor="journal-book">Pages about</Label>
            <Choice
              id="journal-book"
              value={book}
              options={[["", "Every book"], ...books]}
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
              label="In use or set aside"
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
              Clear the search
            </Button>
          </>
        )}
      </div>
    </search>
  );
}

export function Choice({
  id,
  label,
  value,
  options,
  onChange,
}: {
  id?: string;
  label?: string;
  value: string;
  options: string[][];
  onChange: (value: string) => void;
}) {
  return (
    <select
      id={id}
      aria-label={label}
      className={cn(FIELD, "h-11 w-auto max-w-full px-3 sm:max-w-[20rem]")}
      value={value}
      onChange={(event) => onChange(event.target.value)}
    >
      {options.map(([key, name]) => (
        <option key={key} value={key}>
          {name}
        </option>
      ))}
    </select>
  );
}
