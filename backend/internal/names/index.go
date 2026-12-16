package names

import "strings"

const (
	MethodExactFull = "exact_full"
	MethodAlias     = "alias"
	MethodExactLast = "exact_last"
	MethodFuzzy     = "fuzzy"

	StatusResolved  = "resolved"
	StatusUnknown   = "unknown"
	StatusAmbiguous = "ambiguous"
)

// Player is one NFL identity. ID is the canonical player_id from the database.
// Equal display names are still distinct when their IDs differ.
type Player struct {
	ID          string
	DisplayName string
	FirstName   string
	LastName    string
	Suffix      string
	Name        string
}

// Resolution is the name match before a question's answer pool is applied.
type Resolution struct {
	Status     string
	PlayerID   string
	PlayerName string
	Method     string
}

// Index is an in-memory lookup of every loaded player. It is safe for
// concurrent reads after New returns.
type Index struct {
	players []Player
	exact   map[string][]int
	last    map[string][]int
	suffix  []string
	alias   map[string]aliasBinding
	forms   []fuzzyForm
	byLen   map[int][]int
}

type aliasBinding struct {
	ids      []int
	conflict bool
}

type fuzzyForm struct {
	player  int
	suffix  string
	letters string
	first   string
	last    string
}

type nameForm struct {
	tokens  []string
	suffix  string
	first   string
	last    string
	letters string
	keys    []string
}

// New builds the index. A nil alias list uses DefaultAliases; an empty list
// installs no nicknames.
func New(players []Player, aliases []Alias) *Index {
	if aliases == nil {
		aliases = DefaultAliases
	}
	idx := &Index{
		players: make([]Player, 0, len(players)),
		exact:   make(map[string][]int, len(players)*2),
		last:    make(map[string][]int),
		alias:   make(map[string]aliasBinding),
		byLen:   make(map[int][]int),
	}
	bareTokens := make([][]string, 0)
	bareOwner := make([]int, 0)

	for _, raw := range players {
		if strings.TrimSpace(raw.ID) == "" {
			continue
		}
		raw.Name = CanonicalName(raw.DisplayName, raw.Suffix)
		id := len(idx.players)
		idx.players = append(idx.players, raw)
		idx.suffix = append(idx.suffix, "")

		display := identityForm(raw.DisplayName, raw.Suffix)
		idx.suffix[id] = display.suffix
		idx.addForm(id, display)
		idx.addLastName(id, raw.LastName, display)

		legal := identityForm(strings.TrimSpace(raw.FirstName)+" "+strings.TrimSpace(raw.LastName), display.suffix)
		if len(legal.tokens) >= 2 && legal.keys[0] != display.keys[0] {
			idx.addForm(id, legal)
		}
		if display.suffix != "" {
			bareTokens = append(bareTokens, display.tokens)
			bareOwner = append(bareOwner, id)
		}
	}

	claims := map[string][]int{}
	claimTokens := map[string][]string{}
	for i, tokens := range bareTokens {
		bare := joinName(tokens, "", " ")
		if len(idx.exact[bare]) > 0 {
			continue
		}
		owner := bareOwner[i]
		claims[bare] = addID(claims[bare], owner)
		claimTokens[bare] = tokens
	}
	for bare, ids := range claims {
		if len(ids) != 1 {
			continue
		}
		form := rekey(nameForm{tokens: claimTokens[bare], suffix: ""})
		idx.addForm(ids[0], form)
	}

	idx.bindAliases(aliases)
	return idx
}

func (idx *Index) Len() int { return len(idx.players) }

func (idx *Index) Player(i int) Player { return idx.players[i] }

// Exact returns every player whose normalized full name matches the input.
func (idx *Index) Exact(input string) []Player {
	ids := idx.lookupExact(Parse(input))
	out := make([]Player, len(ids))
	for i, id := range ids {
		out[i] = idx.players[id]
	}
	return out
}

func identityForm(displayName, suffixColumn string) nameForm {
	parsed := Parse(displayName)
	suffix := parsed.Suffix
	if suffix == "" {
		suffix = NormalizeSuffix(suffixColumn)
	}
	return rekey(nameForm{
		tokens:  parsed.Tokens,
		suffix:  suffix,
		first:   parsed.First,
		last:    parsed.Last,
		letters: parsed.Letters,
	})
}

func rekey(f nameForm) nameForm {
	f.letters = lettersOnly(strings.Join(f.tokens, ""))
	if len(f.tokens) > 0 {
		f.first = f.tokens[0]
		f.last = f.tokens[len(f.tokens)-1]
	}
	spaced := joinName(f.tokens, f.suffix, " ")
	compact := joinName(f.tokens, f.suffix, "")
	f.keys = []string{spaced}
	if compact != spaced {
		f.keys = append(f.keys, compact)
	}
	return f
}

func (idx *Index) addForm(player int, form nameForm) {
	if len(form.tokens) == 0 {
		return
	}
	for _, key := range form.keys {
		idx.exact[key] = addID(idx.exact[key], player)
	}
	ff := fuzzyForm{
		player:  player,
		suffix:  form.suffix,
		letters: form.letters,
		first:   form.first,
		last:    form.last,
	}
	idx.forms = append(idx.forms, ff)
	n := len(form.letters)
	idx.byLen[n] = append(idx.byLen[n], len(idx.forms)-1)
}

func (idx *Index) addLastName(player int, lastName string, display nameForm) {
	key := surnameKey(lastName)
	if key == "" {
		key = display.last
	}
	if key == "" {
		return
	}
	idx.last[key] = addID(idx.last[key], player)
}

func surnameKey(lastName string) string {
	parsed := Parse(lastName)
	if len(parsed.Tokens) == 0 {
		return ""
	}
	return strings.Join(parsed.Tokens, " ")
}

func (idx *Index) bindAliases(aliases []Alias) {
	for _, a := range aliases {
		key := Parse(a.Alias).Key
		if key == "" {
			continue
		}
		ids := idx.lookupExact(Parse(a.Target))
		if len(ids) == 0 {
			continue
		}
		binding := idx.alias[key]
		for _, id := range ids {
			binding.ids = addID(binding.ids, id)
		}
		if len(ids) != 1 || len(binding.ids) != 1 {
			binding.conflict = true
		}
		idx.alias[key] = binding
	}
}

func (idx *Index) lookupExact(p Parsed) []int {
	if ids := idx.exact[p.Key]; len(ids) > 0 {
		return ids
	}
	if p.Compact != "" && p.Compact != p.Key {
		if ids := idx.exact[p.Compact]; len(ids) > 0 {
			return ids
		}
	}
	// Jr / Sr / II / III / IV on the submission is optional. A spelled-out
	// suffix still wins above, so "Robert Griffin III" does not become "Robert Griffin".
	if p.Suffix == "" {
		return nil
	}
	bare := Parse(strings.Join(p.Tokens, " "))
	if ids := idx.exact[bare.Key]; len(ids) > 0 {
		return ids
	}
	if bare.Compact != "" && bare.Compact != bare.Key {
		return idx.exact[bare.Compact]
	}
	return nil
}

func addID(dst []int, id int) []int {
	for _, existing := range dst {
		if existing == id {
			return dst
		}
	}
	return append(dst, id)
}

func resolved(p Player, method string) Resolution {
	return Resolution{
		Status:     StatusResolved,
		PlayerID:   p.ID,
		PlayerName: p.Name,
		Method:     method,
	}
}
