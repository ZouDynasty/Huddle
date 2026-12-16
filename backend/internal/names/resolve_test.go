package names

import "testing"

func famous() *Index {
	return New([]Player{
		{ID: "mahomes", DisplayName: "Patrick Mahomes", FirstName: "Patrick", LastName: "Mahomes"},
		{ID: "burrow", DisplayName: "Joe Burrow", FirstName: "Joseph", LastName: "Burrow"},
		{ID: "brady", DisplayName: "Tom Brady", FirstName: "Thomas", LastName: "Brady"},
		{ID: "jefferson", DisplayName: "Justin Jefferson", FirstName: "Justin", LastName: "Jefferson"},
		{ID: "smith-a", DisplayName: "Steve Smith", FirstName: "Steven", LastName: "Smith"},
		{ID: "smith-b", DisplayName: "Steve Smith", FirstName: "Stevonne", LastName: "Smith"},
		{ID: "smith-c", DisplayName: "Joe Smith", FirstName: "Joe", LastName: "Smith"},
		{ID: "rg3", DisplayName: "Robert Griffin III", FirstName: "Robert", LastName: "Griffin"},
		{ID: "griffin", DisplayName: "Robert Griffin", FirstName: "Robert", LastName: "Griffin"},
		{ID: "obj", DisplayName: "Odell Beckham Jr.", FirstName: "Odell", LastName: "Beckham"},
		{ID: "devon", DisplayName: "De'Von Achane", FirstName: "De'Von", LastName: "Achane"},
		{ID: "isa", DisplayName: "Isa Abdul-Quddus", FirstName: "Isa", LastName: "Abdul-Quddus"},
		{ID: "clay", DisplayName: "Clay Matthews", FirstName: "William", LastName: "Matthews"},
		{ID: "clay3", DisplayName: "Clay Matthews", FirstName: "William", LastName: "Matthews", Suffix: "III"},
		{ID: "frank", DisplayName: "Frank Alexander", FirstName: "Frank", LastName: "Alexander", Suffix: "Jr."},
		{ID: "aj", DisplayName: "A.J. Brown", FirstName: "Arthur", LastName: "Brown"},
		{ID: "bo", DisplayName: "Bo Nix", FirstName: "Bo", LastName: "Nix"},
		{ID: "box", DisplayName: "Bo Nox", FirstName: "Bo", LastName: "Nox"},
		{ID: "jose", DisplayName: "Jose Ramirez", FirstName: "Jose", LastName: "Ramirez"},
	}, nil)
}

func TestExactFullName(t *testing.T) {
	idx := famous()
	got := idx.Resolve("  jOe   bUrRoW ")
	if got.Status != StatusResolved || got.PlayerID != "burrow" || got.Method != MethodExactFull {
		t.Fatalf("%+v", got)
	}
	legal := idx.Resolve("Joseph Burrow")
	if legal.PlayerID != "burrow" || legal.Method != MethodExactFull {
		t.Fatalf("legal name: %+v", legal)
	}
	if got := idx.Resolve("Thomas Brady"); got.PlayerID != "brady" {
		t.Fatalf("thomas brady: %+v", got)
	}
	if got := idx.Resolve("Devon Achane"); got.PlayerID != "devon" {
		t.Fatalf("apostrophe: %+v", got)
	}
	if got := idx.Resolve("Isa Abdul Quddus"); got.PlayerID != "isa" {
		t.Fatalf("hyphen: %+v", got)
	}
	if got := idx.Resolve("José Ramírez"); got.PlayerID != "jose" {
		t.Fatalf("accent: %+v", got)
	}
	for _, input := range []string{"AJ Brown", "A.J. Brown", "A J Brown"} {
		if got := idx.Resolve(input); got.PlayerID != "aj" || got.Method != MethodExactFull {
			t.Fatalf("%q -> %+v", input, got)
		}
	}
}

func TestTypedSuffixIsOptional(t *testing.T) {
	idx := New([]Player{
		{ID: "rice", DisplayName: "Jerry Rice", FirstName: "Jerry", LastName: "Rice"},
		{ID: "rg3", DisplayName: "Robert Griffin III", FirstName: "Robert", LastName: "Griffin"},
		{ID: "griffin", DisplayName: "Robert Griffin", FirstName: "Robert", LastName: "Griffin"},
	}, []Alias{})
	got := idx.Resolve("Jerry Rice Jr.")
	if got.Status != StatusResolved || got.PlayerID != "rice" || got.Method != MethodExactFull {
		t.Fatalf("jr ignored: %+v", got)
	}
	if plain, third := idx.Resolve("Robert Griffin"), idx.Resolve("Robert Griffin III"); plain.PlayerID != "griffin" || third.PlayerID != "rg3" {
		t.Fatalf("suffix identity: %+v %+v", plain, third)
	}
}

func TestSuffixAndNickname(t *testing.T) {
	idx := famous()
	for _, input := range []string{"Robert Griffin, III", "Robert Griffin III", "RG3", "R.G.3", "rgiii"} {
		got := idx.Resolve(input)
		if got.PlayerID != "rg3" {
			t.Fatalf("%q -> %+v", input, got)
		}
	}
	plain := idx.Resolve("Robert Griffin")
	if plain.PlayerID != "griffin" || plain.Method != MethodExactFull {
		t.Fatalf("unsuffixed griffin: %+v", plain)
	}
	obj := idx.Resolve("OBJ")
	full := idx.Resolve("Odell Beckham Jr")
	if obj.PlayerID != "obj" || full.PlayerID != obj.PlayerID {
		t.Fatalf("alias and full name diverged: %+v %+v", obj, full)
	}
	clay := idx.Resolve("Clay Matthews")
	clay3 := idx.Resolve("Clay Matthews III")
	if clay.PlayerID != "clay" || clay3.PlayerID != "clay3" {
		t.Fatalf("clay: %+v %+v", clay, clay3)
	}
	frank := idx.Resolve("Frank Alexander")
	frankJr := idx.Resolve("Frank Alexander Jr.")
	if frank.PlayerID != "frank" || frankJr.PlayerID != "frank" {
		t.Fatalf("sole jr: %+v %+v", frank, frankJr)
	}
}

func TestDuplicateFullNameStaysAmbiguousWithoutAQuestion(t *testing.T) {
	got := famous().Resolve("Steve Smith")
	if got.Status != StatusAmbiguous || got.Method != MethodExactFull || got.PlayerID != "" {
		t.Fatalf("%+v", got)
	}
}

func TestUniqueAndCommonSurnames(t *testing.T) {
	idx := famous()
	got := idx.Resolve("Mahomes")
	if got.PlayerID != "mahomes" || got.Method != MethodExactLast {
		t.Fatalf("unique surname: %+v", got)
	}
	smith := idx.Resolve("Smith")
	if smith.Status != StatusAmbiguous || smith.Method != MethodExactLast {
		t.Fatalf("common surname: %+v", smith)
	}
	if got := idx.Resolve("Patrick"); got.Status != StatusUnknown {
		t.Fatalf("first name: %+v", got)
	}
	if got := idx.Resolve("Bradi"); got.Status != StatusUnknown || got.PlayerID != "" {
		t.Fatalf("misspelled surname: %+v", got)
	}
	if got := idx.Resolve("Bradey"); got.Status != StatusUnknown {
		t.Fatalf("longer misspelled surname: %+v", got)
	}
}

func TestFuzzyFullNames(t *testing.T) {
	idx := famous()
	cases := []struct {
		input, id string
	}{
		{"Joe Burro", "burrow"},
		{"Jow Burro", "burrow"},
		{"Tom Brday", "brady"},
		{"Justin Jeferson", "jefferson"},
		{"Justin Jefersn", "jefferson"},
		{"Jsutin Jefferson", "jefferson"},
	}
	for _, tc := range cases {
		got := idx.Resolve(tc.input)
		if got.Status != StatusResolved || got.PlayerID != tc.id || got.Method != MethodFuzzy {
			t.Fatalf("%q -> %+v", tc.input, got)
		}
	}
	if got := idx.Resolve("Patrick Mahozzz"); got.Status != StatusUnknown {
		t.Fatalf("three edits: %+v", got)
	}
	if got := idx.Resolve("Zzzzzz Qqqqqq"); got.Status != StatusUnknown {
		t.Fatalf("unknown: %+v", got)
	}
}

func TestShortNamesAreNotFuzzy(t *testing.T) {
	got := famous().Resolve("Bo Nax")
	if got.Status != StatusUnknown {
		t.Fatalf("short name was corrected: %+v", got)
	}
}

func TestFuzzyDoesNotCrossSuffixes(t *testing.T) {
	got := famous().Resolve("Robert Griffn")
	if got.PlayerID != "griffin" {
		t.Fatalf("typo crossed onto RG3: %+v", got)
	}
}

func TestAmbiguousFuzzyIgnoresNothing(t *testing.T) {
	idx := New([]Player{
		{ID: "smith", DisplayName: "John Smith", FirstName: "John", LastName: "Smith"},
		{ID: "smitt", DisplayName: "John Smitt", FirstName: "John", LastName: "Smitt"},
	}, []Alias{})
	got := idx.Resolve("John Smit")
	if got.Status != StatusAmbiguous || got.Method != MethodFuzzy || got.PlayerID != "" {
		t.Fatalf("%+v", got)
	}
}

func TestTwoEditPrefersSharedNameComponent(t *testing.T) {
	idx := New([]Player{
		{ID: "smith", DisplayName: "John Smith", FirstName: "John", LastName: "Smith"},
		{ID: "smut", DisplayName: "Jahn Smut", FirstName: "Jahn", LastName: "Smut"},
	}, []Alias{})
	if dSmith, dSmut := Distance("johnsmt", "johnsmith"), Distance("johnsmt", "jahnsmut"); dSmith != 2 || dSmut != 2 {
		t.Fatalf("fixture distances smith=%d smut=%d", dSmith, dSmut)
	}
	got := idx.Resolve("John Smt")
	if got.PlayerID != "smith" || got.Method != MethodFuzzy {
		t.Fatalf("%+v", got)
	}
}

func TestIsolatedTwoEditWithoutSharedComponent(t *testing.T) {
	only := New([]Player{
		{ID: "burrow", DisplayName: "Joe Burrow", FirstName: "Joseph", LastName: "Burrow"},
	}, []Alias{})
	if got := only.Resolve("Jow Burro"); got.PlayerID != "burrow" {
		t.Fatalf("isolated: %+v", got)
	}
	both := New([]Player{
		{ID: "burrow", DisplayName: "Joe Burrow", FirstName: "Joseph", LastName: "Burrow"},
		{ID: "barro", DisplayName: "Joe Barro", FirstName: "Joe", LastName: "Barro"},
	}, []Alias{})
	if got := both.Resolve("Jow Burro"); got.Status != StatusAmbiguous || got.PlayerID != "" {
		t.Fatalf("two plausible corrections: %+v", got)
	}
}

func TestConflictingAliasIsNotResolved(t *testing.T) {
	idx := New([]Player{
		{ID: "burrow", DisplayName: "Joe Burrow", FirstName: "Joseph", LastName: "Burrow"},
		{ID: "brady", DisplayName: "Tom Brady", FirstName: "Thomas", LastName: "Brady"},
	}, []Alias{
		{Alias: "flash", Target: "Joe Burrow"},
		{Alias: "flash", Target: "Tom Brady"},
	})
	got := idx.Resolve("flash")
	if got.Status != StatusAmbiguous || got.Method != MethodAlias {
		t.Fatalf("%+v", got)
	}
	if got := idx.Resolve("flashh"); got.Status != StatusUnknown {
		t.Fatalf("alias was fuzzy-corrected: %+v", got)
	}
}

func TestTwoPlayersWithTheSameLettersStaySeparate(t *testing.T) {
	idx := New([]Player{
		{ID: "wr", DisplayName: "Justin Jefferson", FirstName: "Justin", LastName: "Jefferson"},
		{ID: "lb", DisplayName: "Justin Jefferson", FirstName: "Justin", LastName: "Jefferson"},
	}, []Alias{})
	exact := idx.Resolve("Justin Jefferson")
	fuzzy := idx.Resolve("Justin Jeferson")
	if exact.Status != StatusAmbiguous || exact.Method != MethodExactFull {
		t.Fatalf("exact: %+v", exact)
	}
	if fuzzy.Status != StatusAmbiguous || fuzzy.Method != MethodFuzzy || fuzzy.PlayerID != "" {
		t.Fatalf("fuzzy should not pick either identity: %+v", fuzzy)
	}
}
