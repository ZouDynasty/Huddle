package names

// Resolve maps a submission onto one player in the full database.
// Question eligibility is not consulted. Exact full names, exact aliases, and
// exact surnames are never passed on to fuzzy matching.
func (idx *Index) Resolve(input string) Resolution {
	parsed := Parse(input)
	if len(parsed.Tokens) == 0 {
		return Resolution{Status: StatusUnknown}
	}
	if ids := idx.lookupExact(parsed); len(ids) > 0 {
		if len(ids) == 1 {
			return resolved(idx.players[ids[0]], MethodExactFull)
		}
		return Resolution{Status: StatusAmbiguous, Method: MethodExactFull}
	}
	if binding, ok := idx.alias[parsed.Key]; ok {
		if binding.conflict || len(binding.ids) != 1 {
			return Resolution{Status: StatusAmbiguous, Method: MethodAlias}
		}
		return resolved(idx.players[binding.ids[0]], MethodAlias)
	}
	if len(parsed.Tokens) == 1 {
		return idx.exactLast(parsed)
	}
	return idx.fuzzy(parsed)
}

func (idx *Index) exactLast(p Parsed) Resolution {
	ids := idx.last[p.Tokens[0]]
	if p.Suffix != "" {
		filtered := make([]int, 0, len(ids))
		for _, id := range ids {
			if idx.suffix[id] == p.Suffix {
				filtered = append(filtered, id)
			}
		}
		ids = filtered
	}
	switch len(ids) {
	case 0:
		return Resolution{Status: StatusUnknown}
	case 1:
		return resolved(idx.players[ids[0]], MethodExactLast)
	default:
		return Resolution{Status: StatusAmbiguous, Method: MethodExactLast}
	}
}

type fuzzyHit struct {
	dist       int
	exactFirst bool
	exactLast  bool
}

// fuzzy allows at most two edits on the letters of a first-and-last submission.
// Names of 1–5 letters are exact-only. A suffix must match exactly, so a typo
// cannot move one player onto a different suffix.
func (idx *Index) fuzzy(p Parsed) Resolution {
	n := len(p.Letters)
	if n < 6 || len(p.Tokens) < 2 {
		return Resolution{Status: StatusUnknown}
	}
	hits := map[int]fuzzyHit{}
	for length := n - 2; length <= n+2; length++ {
		for _, formID := range idx.byLen[length] {
			form := idx.forms[formID]
			if form.suffix != p.Suffix {
				continue
			}
			dist := osa(p.Letters, form.letters, 2)
			if dist > 2 {
				continue
			}
			hit, seen := hits[form.player]
			first := form.first == p.First
			last := form.last == p.Last
			if !seen || dist < hit.dist {
				hits[form.player] = fuzzyHit{dist: dist, exactFirst: first, exactLast: last}
				continue
			}
			if dist == hit.dist {
				if first {
					hit.exactFirst = true
				}
				if last {
					hit.exactLast = true
				}
				hits[form.player] = hit
			}
		}
	}
	if len(hits) == 0 {
		return Resolution{Status: StatusUnknown}
	}
	best := 3
	for _, hit := range hits {
		if hit.dist < best {
			best = hit.dist
		}
	}
	atBest := playerIDsAt(hits, best)
	if best <= 1 {
		return uniqueFuzzy(idx, atBest)
	}
	if n >= 11 {
		return uniqueFuzzy(idx, atBest)
	}
	preferred := map[int]fuzzyHit{}
	for id, hit := range hits {
		if hit.exactFirst || hit.exactLast {
			preferred[id] = hit
		}
	}
	if len(preferred) > 0 {
		prefBest := 3
		for _, hit := range preferred {
			if hit.dist < prefBest {
				prefBest = hit.dist
			}
		}
		return uniqueFuzzy(idx, playerIDsAt(preferred, prefBest))
	}
	return uniqueFuzzy(idx, atBest)
}

func playerIDsAt(hits map[int]fuzzyHit, dist int) []int {
	out := make([]int, 0, 2)
	for id, hit := range hits {
		if hit.dist == dist {
			out = append(out, id)
		}
	}
	return out
}

func uniqueFuzzy(idx *Index, ids []int) Resolution {
	if len(ids) == 1 {
		return resolved(idx.players[ids[0]], MethodFuzzy)
	}
	if len(ids) == 0 {
		return Resolution{Status: StatusUnknown}
	}
	return Resolution{Status: StatusAmbiguous, Method: MethodFuzzy}
}
