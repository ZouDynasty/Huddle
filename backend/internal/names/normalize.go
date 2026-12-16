package names

import (
	"strings"
	"unicode"

	"golang.org/x/text/unicode/norm"
)

// suffixCanon maps formatting variants onto one suffix identity.
// The suffix is part of the identity: "Robert Griffin" and "Robert Griffin III"
// stay different players, while "Jr", "Jr.", and "Junior" do not.
var suffixCanon = map[string]string{
	"jr":     "jr",
	"junior": "jr",
	"sr":     "sr",
	"senior": "sr",
	"ii":     "ii",
	"iii":    "iii",
	"iv":     "iv",
	"v":      "v",
}

// Parsed is a submission or stored name after normalization.
type Parsed struct {
	Tokens  []string
	Suffix  string
	First   string
	Last    string
	Key     string // tokens separated by spaces, suffix included
	Compact string // tokens concatenated, suffix still separated
	Letters string // letters only, suffix excluded
}

// Parse normalizes case, accents, punctuation, and a trailing suffix.
// A value that is only a suffix ("Jr.") has no name tokens.
func Parse(raw string) Parsed {
	parts := strings.Fields(fold(raw))
	suffix := ""
	if n := len(parts); n > 1 {
		if s, ok := suffixCanon[parts[n-1]]; ok {
			suffix = s
			parts = parts[:n-1]
		}
	} else if n == 1 {
		if _, ok := suffixCanon[parts[0]]; ok {
			return Parsed{}
		}
	}
	p := Parsed{Tokens: parts, Suffix: suffix}
	if len(parts) > 0 {
		p.First = parts[0]
		p.Last = parts[len(parts)-1]
	}
	p.Letters = lettersOnly(strings.Join(parts, ""))
	p.Key = joinName(parts, suffix, " ")
	p.Compact = joinName(parts, suffix, "")
	return p
}

// NormalizeSuffix returns a canonical suffix, or "" when the column is not one
// (the player table has a few non-suffix values such as a middle name).
func NormalizeSuffix(raw string) string {
	token := strings.TrimSpace(fold(raw))
	if token == "" || strings.Contains(token, " ") {
		return ""
	}
	return suffixCanon[token]
}

func fold(s string) string {
	s = norm.NFKD.String(s)
	var b strings.Builder
	b.Grow(len(s))
	for _, r := range s {
		if unicode.Is(unicode.Mn, r) || isApostrophe(r) || r == '.' {
			continue
		}
		if unicode.IsLetter(r) || unicode.IsDigit(r) {
			b.WriteRune(unicode.ToLower(r))
			continue
		}
		b.WriteByte(' ')
	}
	return b.String()
}

func isApostrophe(r rune) bool {
	switch r {
	case '\'', '’', '‘', '`', '´', 'ʼ', '′', '‛':
		return true
	default:
		return false
	}
}

func lettersOnly(s string) string {
	var b strings.Builder
	b.Grow(len(s))
	for _, r := range s {
		if unicode.IsLetter(r) {
			b.WriteRune(r)
		}
	}
	return b.String()
}

func joinName(tokens []string, suffix, sep string) string {
	base := strings.Join(tokens, sep)
	if suffix == "" {
		return base
	}
	if base == "" {
		return suffix
	}
	return base + " " + suffix
}

func prettySuffix(suffix string) string {
	switch suffix {
	case "jr":
		return "Jr."
	case "sr":
		return "Sr."
	case "ii":
		return "II"
	case "iii":
		return "III"
	case "iv":
		return "IV"
	case "v":
		return "V"
	default:
		return ""
	}
}

// CanonicalName is the display name, with a stored suffix appended when the
// display string itself omitted it.
func CanonicalName(displayName, suffixColumn string) string {
	displayName = strings.TrimSpace(displayName)
	parsed := Parse(displayName)
	if parsed.Suffix != "" || len(parsed.Tokens) == 0 {
		return displayName
	}
	suf := NormalizeSuffix(suffixColumn)
	if suf == "" {
		return displayName
	}
	return displayName + " " + prettySuffix(suf)
}
