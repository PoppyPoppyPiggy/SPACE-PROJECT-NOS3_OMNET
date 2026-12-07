#ifndef DTWIN_DTSTATUSSOURCE_H
#define DTWIN_DTSTATUSSOURCE_H

#include <string>

namespace dtwin {

/**
 * Module that adds one line to the node text (display string t). When more than one module writes text on a node
 * (e.g. ground station = firewall counts + antenna pointing), DtFirewallAcl appends the text of sibling modules with this interface.
 */
class DtStatusSource
{
  public:
    virtual ~DtStatusSource() {}
    virtual std::string statusText() const = 0;
    /** If not empty, used as the node text colour (warnings, etc.) */
    virtual std::string statusColor() const { return ""; }
};

} // namespace dtwin

#endif
