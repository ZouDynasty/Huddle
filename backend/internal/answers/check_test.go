package answers

import (
	"testing"

	"huddle/backend/internal/names"
)

func service() *Service {
	return &Service{
		Index: names.New([]names.Player{
			{ID: "mahomes", DisplayName: "Patrick Mahomes", FirstName: "Patrick", LastName: "Mahomes"},
			{ID: "burrow", DisplayName: "Joe Burrow", FirstName: "Joseph", LastName: "Burrow"},
			{ID: "brady", DisplayName: "Tom Brady", FirstName: "Thomas", LastName: "Brady"},
			{ID: "jefferson", DisplayName: "Justin Jefferson", FirstName: "Justin", LastName: "Jefferson"},
			{ID: "jefferson-lb", DisplayName: "Justin Jefferson", FirstName: "Justin", LastName: "Jefferson"},
			{ID: "smith-a", DisplayName: "Steve Smith", FirstName: "Steven", LastName: "Smith"},
			{ID: "smith-b", DisplayName: "Steve Smith", FirstName: "Stevonne", LastName: "Smith"},
			{ID: "griffin", DisplayName: "Robert Griffin", FirstName: "Robert", LastName: "Griffin"},
			{ID: "rg3", DisplayName: "Robert Griffin III", FirstName: "Robert", LastName: "Griffin"},
			{ID: "obj", DisplayName: "Odell Beckham Jr.", FirstName: "Odell", LastName: "Beckham"},
			{ID: "burro", DisplayName: "Joe Burro", FirstName: "Joe", LastName: "Burro"},
		}, nil),
		Pools: map[string]map[string]struct{}{
			"q-burrow":     {"burrow": {}},
			"q-jefferson":  {"jefferson": {}},
			"q-smith-one":  {"smith-a": {}},
			"q-smith-both": {"smith-a": {}, "smith-b": {}},
			"q-smith-none": {"mahomes": {}},
			"q-rg3":        {"rg3": {}},
			"q-empty":      {},
		},
	}
}

func TestCorrectIncorrectUnknownAmbiguous(t *testing.T) {
	svc := service()
	got, err := svc.Check("q-burrow", "Joe Burrow")
	if err != nil || got.Status != StatusCorrect || got.PlayerID != "burrow" || got.Method != names.MethodExactFull {
		t.Fatalf("%v %+v", err, got)
	}
	miss, err := svc.Check("q-burrow", "Tom Brady")
	if err != nil || miss.Status != StatusIncorrect || miss.PlayerID != "brady" || miss.Method != names.MethodExactFull {
		t.Fatalf("ineligible exact name: %v %+v", err, miss)
	}
	unknown, err := svc.Check("q-burrow", "Zzzzzz Qqqqqq")
	if err != nil || unknown.Status != StatusUnknown || unknown.PlayerID != "" {
		t.Fatalf("unknown: %v %+v", err, unknown)
	}
	if _, err := svc.Check("missing", "Joe Burrow"); err != ErrQuestionNotFound {
		t.Fatalf("missing question: %v", err)
	}
}

func TestDuplicateNameUsesEligibilityOnlyForExactMatches(t *testing.T) {
	svc := service()
	one, err := svc.Check("q-smith-one", "Steve Smith")
	if err != nil || one.Status != StatusCorrect || one.PlayerID != "smith-a" {
		t.Fatalf("one eligible: %v %+v", err, one)
	}
	both, err := svc.Check("q-smith-both", "Steve Smith")
	if err != nil || both.Status != StatusAmbiguous || both.PlayerID != "" {
		t.Fatalf("two eligible: %v %+v", err, both)
	}
	none, err := svc.Check("q-smith-none", "Steve Smith")
	if err != nil || none.Status != StatusIncorrect || none.PlayerID != "" {
		t.Fatalf("none eligible: %v %+v", err, none)
	}

	jj, err := svc.Check("q-jefferson", "Justin Jefferson")
	if err != nil || jj.Status != StatusCorrect || jj.PlayerID != "jefferson" {
		t.Fatalf("exact duplicate disambiguated: %v %+v", err, jj)
	}
	typo, err := svc.Check("q-jefferson", "Justin Jeferson")
	if err != nil || typo.Status != StatusAmbiguous || typo.PlayerID != "" {
		t.Fatalf("fuzzy duplicate must stay ambiguous: %v %+v", err, typo)
	}
}

func TestIneligibleExactNameIsNotAutocorrected(t *testing.T) {
	svc := service()
	got, err := svc.Check("q-burrow", "Joe Burro")
	if err != nil || got.Status != StatusIncorrect || got.PlayerID != "burro" || got.Method != names.MethodExactFull {
		t.Fatalf("real ineligible name was corrected: %v %+v", err, got)
	}
	griffin, err := svc.Check("q-rg3", "Robert Griffin")
	if err != nil || griffin.Status != StatusIncorrect || griffin.PlayerID != "griffin" {
		t.Fatalf("unsuffixed name corrected into RG3: %v %+v", err, griffin)
	}
	rg3, err := svc.Check("q-rg3", "RG3")
	full, fullErr := svc.Check("q-rg3", "Odell Beckham Junior")
	obj, objErr := svc.Check("q-empty", "OBJ")
	if err != nil || rg3.PlayerID != "rg3" || rg3.Status != StatusCorrect {
		t.Fatalf("rg3: %v %+v", err, rg3)
	}
	if objErr != nil || fullErr != nil || obj.PlayerID != "obj" || full.PlayerID != "obj" {
		t.Fatalf("repeated id: obj %v %+v full %v %+v", objErr, obj, fullErr, full)
	}
	if obj.PlayerID != full.PlayerID {
		t.Fatal("alias and suffix spelling produced different player ids")
	}
}

func TestFuzzyAmbiguityIgnoresEligibility(t *testing.T) {
	svc := &Service{
		Index: names.New([]names.Player{
			{ID: "smith", DisplayName: "John Smith", FirstName: "John", LastName: "Smith"},
			{ID: "smitt", DisplayName: "John Smitt", FirstName: "John", LastName: "Smitt"},
		}, []names.Alias{}),
		Pools: map[string]map[string]struct{}{"q": {"smith": {}}},
	}
	got, err := svc.Check("q", "John Smit")
	if err != nil || got.Status != StatusAmbiguous || got.PlayerID != "" {
		t.Fatalf("eligible candidate was preferred: %v %+v", err, got)
	}
}
