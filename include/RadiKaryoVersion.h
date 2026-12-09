#ifndef RADIKARYO_VERSION_H
#define RADIKARYO_VERSION_H

// RadiKaryo version, shown by "radikaryo -v" / "--version", at the start of every run, in the summary files and in the web viewer.
// Change it here only; everything else reads it from this header.
#define RADIKARYO_VERSION "1.6"

namespace radikaryo
{

inline constexpr const char* RADIKARYO_VERSION_TEXT = "RadiKaryo v" RADIKARYO_VERSION;	// "RadiKaryo v1.6"

} // namespace radikaryo

#endif
