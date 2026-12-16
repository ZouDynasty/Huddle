package names

// Alias maps a nickname onto the player's display name. It is accepted only
// when that name resolves to exactly one player in the loaded database.
type Alias struct {
	Alias  string
	Target string
}

// DefaultAliases are nicknames that identify one NFL player.
// Ambiguous nicknames are omitted; a conflicting alias resolves to ambiguous.
var DefaultAliases = []Alias{
	{Alias: "RG3", Target: "Robert Griffin III"},
	{Alias: "RGIII", Target: "Robert Griffin III"},
	{Alias: "TB12", Target: "Tom Brady"},
	{Alias: "OBJ", Target: "Odell Beckham Jr."},
	{Alias: "CMC", Target: "Christian McCaffrey"},
	{Alias: "Megatron", Target: "Calvin Johnson"},
}
