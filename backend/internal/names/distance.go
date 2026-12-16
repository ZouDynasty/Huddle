package names

// Distance is the optimal string alignment (Damerau–Levenshtein) distance:
// insertion, deletion, substitution, and adjacent transposition each cost 1.
func Distance(a, b string) int {
	limit := len(a)
	if len(b) > limit {
		limit = len(b)
	}
	return osa(a, b, limit)
}

// osa returns the distance, or maxDist+1 when the distance is greater than maxDist.
// Inputs are normalized ASCII, so byte indexing matches letters.
func osa(a, b string, maxDist int) int {
	la, lb := len(a), len(b)
	if la < lb {
		a, b = b, a
		la, lb = lb, la
	}
	if la-lb > maxDist {
		return maxDist + 1
	}
	if maxDist < 0 {
		return 0
	}
	prev := make([]int, lb+1)
	cur := make([]int, lb+1)
	prev2 := make([]int, lb+1)
	for j := 0; j <= lb; j++ {
		if j > maxDist {
			prev[j] = maxDist + 1
		} else {
			prev[j] = j
		}
		cur[j] = maxDist + 1
		prev2[j] = maxDist + 1
	}
	for i := 1; i <= la; i++ {
		cur[0] = i
		if i > maxDist {
			cur[0] = maxDist + 1
		}
		from := i - maxDist
		if from < 1 {
			from = 1
		}
		to := i + maxDist
		if to > lb {
			to = lb
		}
		rowMin := cur[0]
		for j := 1; j < from; j++ {
			cur[j] = maxDist + 1
		}
		for j := from; j <= to; j++ {
			cost := 1
			if a[i-1] == b[j-1] {
				cost = 0
			}
			d := prev[j] + 1
			if ins := cur[j-1] + 1; ins < d {
				d = ins
			}
			if sub := prev[j-1] + cost; sub < d {
				d = sub
			}
			if i > 1 && j > 1 && a[i-1] == b[j-2] && a[i-2] == b[j-1] {
				if tr := prev2[j-2] + 1; tr < d {
					d = tr
				}
			}
			if d > maxDist {
				d = maxDist + 1
			}
			cur[j] = d
			if d < rowMin {
				rowMin = d
			}
		}
		for j := to + 1; j <= lb; j++ {
			cur[j] = maxDist + 1
		}
		if rowMin > maxDist {
			return maxDist + 1
		}
		prev2, prev, cur = prev, cur, prev2
	}
	if prev[lb] > maxDist {
		return maxDist + 1
	}
	return prev[lb]
}
