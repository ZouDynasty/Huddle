package httpapi

import (
	"encoding/json"
	"errors"
	"io"
	"net/http"

	"huddle/backend/internal/answers"
)

// Checker grades one submission.
type Checker interface {
	Check(questionID, answer string) (answers.Result, error)
	PlayerCount() int
	QuestionCount() int
}

type checkRequest struct {
	QuestionID string `json:"question_id"`
	Answer     string `json:"answer"`
}

// New serves the local answer check API.
func New(checker Checker) http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /health", func(w http.ResponseWriter, _ *http.Request) {
		writeJSON(w, http.StatusOK, map[string]any{
			"status":    "ok",
			"players":   checker.PlayerCount(),
			"questions": checker.QuestionCount(),
		})
	})
	mux.HandleFunc("POST /v1/answers/check", func(w http.ResponseWriter, r *http.Request) {
		var req checkRequest
		dec := json.NewDecoder(io.LimitReader(r.Body, 1<<16))
		dec.DisallowUnknownFields()
		if err := dec.Decode(&req); err != nil {
			writeJSON(w, http.StatusBadRequest, map[string]string{"error": "invalid JSON body"})
			return
		}
		if req.QuestionID == "" {
			writeJSON(w, http.StatusBadRequest, map[string]string{"error": "question_id is required"})
			return
		}
		result, err := checker.Check(req.QuestionID, req.Answer)
		if errors.Is(err, answers.ErrQuestionNotFound) {
			writeJSON(w, http.StatusNotFound, map[string]string{"error": "question not found"})
			return
		}
		if err != nil {
			writeJSON(w, http.StatusInternalServerError, map[string]string{"error": "could not grade answer"})
			return
		}
		writeJSON(w, http.StatusOK, result)
	})
	return mux
}

func writeJSON(w http.ResponseWriter, status int, body any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	enc := json.NewEncoder(w)
	enc.SetEscapeHTML(false)
	_ = enc.Encode(body)
}
