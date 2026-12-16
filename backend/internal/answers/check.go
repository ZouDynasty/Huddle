package answers

import (
	"errors"

	"huddle/backend/internal/names"
)

const (
	StatusCorrect   = "correct"
	StatusIncorrect = "incorrect"
	StatusUnknown   = "unknown"
	StatusAmbiguous = "ambiguous"
)

// ErrQuestionNotFound means the id is not in the loaded question bank.
var ErrQuestionNotFound = errors.New("question not found")

// Result is the graded submission. PlayerID is set whenever one identity was
// selected, including an ineligible player, so callers can dedupe by id.
type Result struct {
	Status     string `json:"status"`
	PlayerID   string `json:"player_id,omitempty"`
	PlayerName string `json:"player_name,omitempty"`
	Method     string `json:"method,omitempty"`
	QuestionID string `json:"question_id"`
}

// Service grades a name against one question's precomputed player ids.
type Service struct {
	Index *names.Index
	Pools map[string]map[string]struct{}
}

func (s *Service) PlayerCount() int { return s.Index.Len() }

func (s *Service) QuestionCount() int { return len(s.Pools) }

// Check resolves the answer against the whole player index, then accepts it
// only when that player id is in the question pool.
func (s *Service) Check(questionID, answer string) (Result, error) {
	pool, ok := s.Pools[questionID]
	if !ok {
		return Result{}, ErrQuestionNotFound
	}
	out := Result{QuestionID: questionID}
	exact := s.Index.Exact(answer)
	if len(exact) > 1 {
		eligible := make([]names.Player, 0, len(exact))
		for _, player := range exact {
			if _, in := pool[player.ID]; in {
				eligible = append(eligible, player)
			}
		}
		out.Method = names.MethodExactFull
		switch len(eligible) {
		case 1:
			out.Status = StatusCorrect
			out.PlayerID = eligible[0].ID
			out.PlayerName = eligible[0].Name
		case 0:
			out.Status = StatusIncorrect
		default:
			out.Status = StatusAmbiguous
		}
		return out, nil
	}

	res := s.Index.Resolve(answer)
	switch res.Status {
	case names.StatusUnknown:
		out.Status = StatusUnknown
	case names.StatusAmbiguous:
		out.Status = StatusAmbiguous
		out.Method = res.Method
	case names.StatusResolved:
		out.Method = res.Method
		out.PlayerID = res.PlayerID
		out.PlayerName = res.PlayerName
		if _, in := pool[res.PlayerID]; in {
			out.Status = StatusCorrect
		} else {
			out.Status = StatusIncorrect
		}
	default:
		out.Status = StatusUnknown
	}
	return out, nil
}
