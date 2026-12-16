package httpapi

import (
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"huddle/backend/internal/answers"
	"huddle/backend/internal/names"
)

func TestCheckAPI(t *testing.T) {
	svc := &answers.Service{
		Index: names.New([]names.Player{
			{ID: "burrow", DisplayName: "Joe Burrow", FirstName: "Joseph", LastName: "Burrow"},
		}, []names.Alias{}),
		Pools: map[string]map[string]struct{}{"q-burrow": {"burrow": {}}},
	}
	srv := httptest.NewServer(New(svc))
	defer srv.Close()

	health, err := http.Get(srv.URL + "/health")
	if err != nil {
		t.Fatal(err)
	}
	body, _ := io.ReadAll(health.Body)
	health.Body.Close()
	if health.StatusCode != http.StatusOK || !strings.Contains(string(body), `"players":1`) {
		t.Fatalf("health %d %s", health.StatusCode, body)
	}

	res, err := http.Post(srv.URL+"/v1/answers/check", "application/json", strings.NewReader(`{"question_id":"q-burrow","answer":"Joe Burro"}`))
	if err != nil {
		t.Fatal(err)
	}
	body, _ = io.ReadAll(res.Body)
	res.Body.Close()
	if res.StatusCode != http.StatusOK || !strings.Contains(string(body), `"status":"correct"`) || !strings.Contains(string(body), `"player_id":"burrow"`) {
		t.Fatalf("check %d %s", res.StatusCode, body)
	}

	missing, err := http.Post(srv.URL+"/v1/answers/check", "application/json", strings.NewReader(`{"question_id":"nope","answer":"Joe Burrow"}`))
	if err != nil {
		t.Fatal(err)
	}
	missing.Body.Close()
	if missing.StatusCode != http.StatusNotFound {
		t.Fatalf("status %d", missing.StatusCode)
	}

	bad := httptest.NewRequest(http.MethodPost, "/v1/answers/check", strings.NewReader(`{"answer":`))
	rec := httptest.NewRecorder()
	New(svc).ServeHTTP(rec, bad)
	if rec.Code != http.StatusBadRequest {
		t.Fatalf("bad json %d", rec.Code)
	}
}
