package store

import (
	"context"
	"os"
	"testing"
	"time"

	"huddle/backend/internal/answers"
	"huddle/backend/internal/envfile"
	"huddle/backend/internal/names"
)

func TestLiveResolver(t *testing.T) {
	envfile.LoadNearest()
	if os.Getenv("DATABASE_URL") == "" {
		t.Skip("DATABASE_URL is not set")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	cat, err := Load(ctx, os.Getenv("DATABASE_URL"))
	if err != nil {
		t.Fatal(err)
	}
	if cat.PlayerCount() < 1000 || cat.QuestionCount() < 1 {
		t.Fatalf("catalog players=%d questions=%d", cat.PlayerCount(), cat.QuestionCount())
	}

	mahomes := cat.Index.Resolve("Mahomes")
	if mahomes.PlayerID != "00-0033873" || mahomes.Method != names.MethodExactLast || mahomes.PlayerName != "Patrick Mahomes" {
		t.Fatalf("Mahomes: %+v", mahomes)
	}
	smith := cat.Index.Resolve("Smith")
	if smith.Status != names.StatusAmbiguous || smith.Method != names.MethodExactLast {
		t.Fatalf("Smith: %+v", smith)
	}
	if got := cat.Index.Resolve("Bradi"); got.Status != names.StatusUnknown {
		t.Fatalf("Bradi: %+v", got)
	}
	if got := cat.Index.Resolve("Zyzzy"); got.Status != names.StatusUnknown {
		t.Fatalf("unknown token: %+v", got)
	}
	joe := cat.Index.Resolve("Joe Burrow")
	typo := cat.Index.Resolve("Joe Burro")
	if joe.PlayerID != "00-0036442" || typo.PlayerID != joe.PlayerID || typo.Method != names.MethodFuzzy {
		t.Fatalf("burrow exact %+v fuzzy %+v", joe, typo)
	}
	if got := cat.Index.Resolve("Joseph Burrow"); got.PlayerID != joe.PlayerID {
		t.Fatalf("Joseph Burrow: %+v", got)
	}
	if got := cat.Index.Resolve("RG3"); got.PlayerName != "Robert Griffin III" {
		t.Fatalf("RG3: %+v", got)
	}
	plain := cat.Index.Resolve("Robert Griffin")
	if plain.PlayerID == "00-0029665" {
		t.Fatalf("Robert Griffin resolved to RG3: %+v", plain)
	}
	start := time.Now()
	_ = cat.Index.Resolve("Justin Jeferson")
	if elapsed := time.Since(start); elapsed > 200*time.Millisecond {
		t.Fatalf("fuzzy resolve took %s", elapsed)
	}

	var questionID string
	for id, pool := range cat.Pools {
		if _, ok := pool[joe.PlayerID]; !ok {
			continue
		}
		if _, brady := pool["00-0019596"]; brady {
			continue
		}
		questionID = id
		break
	}
	if questionID == "" {
		t.Fatal("no question contains Joe Burrow and excludes Tom Brady")
	}
	correct, err := cat.Check(questionID, "Joe Burro")
	if err != nil || correct.Status != answers.StatusCorrect || correct.PlayerID != joe.PlayerID {
		t.Fatalf("grade fuzzy: %v %+v", err, correct)
	}
	incorrect, err := cat.Check(questionID, "Tom Brady")
	if err != nil || incorrect.Status != answers.StatusIncorrect || incorrect.PlayerID != "00-0019596" {
		t.Fatalf("grade ineligible: %v %+v", err, incorrect)
	}
	same, err := cat.Check(questionID, "OBJ")
	other, err2 := cat.Check(questionID, "Odell Beckham Jr.")
	if err != nil || err2 != nil || same.PlayerID == "" || same.PlayerID != other.PlayerID {
		t.Fatalf("alias id: %v %+v %v %+v", err, same, err2, other)
	}
}
