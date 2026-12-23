const plain = (text) => text?.replaceAll("*", "") ?? "";
const listed = (people) => people.map((person) => `${person.name}: ${person.film_count}`).join("; ");

// O mesmo conteúdo do cartaz em texto, para quem usa leitor de tela
export function describe({ id, description }, profile, strings) {
  if (description) return plain(description);
  const { persona, reading, conflict, temperaments, traits, directors, timeline, places, credits } = profile;
  const descriptions = {
    cover: () =>
      `${strings.card.starring(`@${profile.username}`)} ${persona.title}. ${plain(persona.tagline)}`,
    reading: () => [...reading.paragraphs, reading.verdict].map(plain).join(" "),
    conflict: () =>
      `${conflict.first.name}: ${plain(conflict.first.label)}. ${conflict.second.name}: ${plain(conflict.second.label)}. ${plain(conflict.text)}`,
    temperaments: () =>
      `${[...temperaments.items]
        .sort((a, b) => b.level - a.level)
        .map((item) => item.name)
        .join(", ")}. ${plain(temperaments.text)}`,
    traits: () => listed(traits),
    directors: () => `${listed(directors.people)}. ${plain(directors.text)}`,
    timeline: () =>
      `${timeline.decades.map((entry) => `${entry.decade}: ${entry.film_count}`).join("; ")}. ${plain(timeline.text)}`,
    places: () => `${listed(places.countries)}. ${plain(places.text)}`,
    final: () =>
      `${persona.title}, ${strings.card.filmBy(`@${profile.username}`)}. ${strings.card.credits.cast} ${credits.cast.map((person) => person.name).join(", ")}.`,
  };
  return descriptions[id]();
}
