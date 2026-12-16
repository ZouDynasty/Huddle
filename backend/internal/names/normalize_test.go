package names

import "testing"

func TestParseNormalizesCaseWhitespaceAndPunctuation(t *testing.T) {
	p := Parse("  José   Ramírez  ")
	if p.Key != "jose ramirez" || p.Letters != "joseramirez" {
		t.Fatalf("accent fold: %+v", p)
	}
	devon := Parse("De’Von Achane")
	if devon.Key != "devon achane" {
		t.Fatalf("apostrophe: %+v", devon)
	}
	if Parse("De'Von Achane").Key != devon.Key {
		t.Fatal("apostrophe variants diverged")
	}
	hyphen := Parse("Isa Abdul-Quddus")
	if hyphen.Key != "isa abdul quddus" {
		t.Fatalf("hyphen: %+v", hyphen)
	}
	if Parse("T.J. Ward").Key != "tj ward" || Parse("TJ Ward").Key != "tj ward" {
		t.Fatal("initials did not collapse")
	}
}

func TestSuffixFormattingStaysDistinct(t *testing.T) {
	plain := Parse("Robert Griffin")
	third := Parse("Robert Griffin III")
	comma := Parse("Robert Griffin, III")
	junior := Parse("Robert Griffin Junior")
	jr := Parse("Robert Griffin Jr.")
	if plain.Key != "robert griffin" || plain.Suffix != "" {
		t.Fatalf("plain: %+v", plain)
	}
	if third.Key != "robert griffin iii" || third.Suffix != "iii" || third.Letters != "robertgriffin" {
		t.Fatalf("iii: %+v", third)
	}
	if comma.Key != third.Key {
		t.Fatalf("comma form: %+v", comma)
	}
	if junior.Key != "robert griffin jr" || jr.Key != junior.Key {
		t.Fatalf("jr forms: %q %q", junior.Key, jr.Key)
	}
	if plain.Key == third.Key || junior.Key == third.Key {
		t.Fatal("suffix changed the identity into another suffix")
	}
	if Parse("Jr.").Tokens != nil && len(Parse("Jr.").Tokens) != 0 {
		t.Fatal("bare suffix should not be a name")
	}
	if NormalizeSuffix("Sindre") != "" || NormalizeSuffix("Jr.") != "jr" {
		t.Fatal("suffix column normalization")
	}
	if CanonicalName("Frank Alexander", "Jr.") != "Frank Alexander Jr." {
		t.Fatal("missing display suffix")
	}
	if CanonicalName("Odell Beckham Jr.", "") != "Odell Beckham Jr." {
		t.Fatal("display suffix should be kept")
	}
}

func TestDistanceEditsAndTransposition(t *testing.T) {
	cases := []struct {
		a, b string
		want int
	}{
		{"brady", "brady", 0},
		{"brady", "brday", 1},
		{"burrow", "burro", 1},
		{"jefferson", "jeferson", 1},
		{"abc", "acb", 1},
		{"patrickmahomes", "patrickmahozzz", 3},
		{"kitten", "sitting", 3},
	}
	for _, tc := range cases {
		if got := Distance(tc.a, tc.b); got != tc.want {
			t.Errorf("Distance(%q, %q) = %d, want %d", tc.a, tc.b, got, tc.want)
		}
	}
	if got := osa("patrickmahomes", "patrickmahozzz", 2); got != 3 {
		t.Errorf("capped distance = %d, want 3", got)
	}
}
