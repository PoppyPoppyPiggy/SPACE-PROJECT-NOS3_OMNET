#ifndef DTWIN_DISPLAYCOLORS_H
#define DTWIN_DISPLAYCOLORS_H

// Colours for Qtenv node text (display string t). Kept in one place so that modules use the same colour for the same meaning.

namespace dtwin {

constexpr const char *COLOR_OK = "#1A7F37";        // Normal (green): satellite visible, antenna pointing normal
constexpr const char *COLOR_WARNING = "#CF222E";   // Warning (red): antenna pointing error above tolerance
constexpr const char *COLOR_INACTIVE = "#8C959F";  // Inactive (grey): satellite below the horizon
constexpr const char *COLOR_FIREWALL = "#0550AE";  // Default colour of the firewall count text (blue)

} // namespace dtwin

#endif
