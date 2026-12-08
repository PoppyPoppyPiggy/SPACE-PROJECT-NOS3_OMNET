# NOS3 ground SW (COSMOS) command relay. Runs inside the COSMOS container (jn-gsw).
#
# Lets operator commands reach COSMOS through the OMNeT++ network:
#   satellite mission control (jn-mcs) shell ──TCP 7701 (INET, control network)──▶ this relay ──COSMOS command API (127.0.0.1:7777)──▶ COSMOS
#   ──UDP 6010 (C1)──▶ CryptoLib ──space link (S3)──▶ NOS3 radio-sim ──▶ cFS
# The COSMOS command API is open only inside the container (127.0.0.1:7777), so this relay is the only entry from the network.
#
# One line per connection: a COSMOS command string (e.g. "CFS_RADIO TO_NOOP"). Replies with one line of JSON.
# Only commands on the allow list are accepted. There are two groups.
#   - Commands that do not change the satellite state: NOOP to radio path targets (*_RADIO), enable, resume and pause telemetry downlink
#   - Commands of the mission operations scenario (change the satellite state): star tracker power and use, attitude target and pointing mode, file downlink.
#     These are the commands used by judgment tests T-0120 and T-0121 (ivv/tests); their argument ranges are fixed too
# Empty connections (flow probes) are closed without a reply. Every received command is written to standard output (docker logs jn-gsw).
#
#   nos3.sh relay        # start (nos3.sh up starts it too)
require 'socket'
require 'json'
require 'timeout'
require 'cosmos'
require 'cosmos/script'

PORT = Integer(ENV.fetch('DT_RELAY_PORT', '7701'))
ALLOWED = [
  /\A[A-Z0-9_]+_RADIO [A-Z0-9_]*NOOP(_CC)?\z/,                                   # connection check (no action)
  /\ACFS_RADIO TO_ENABLE_OUTPUT with DEST_IP 'radio-sim', DEST_PORT 5011\z/,     # enable telemetry downlink
  /\ACFS_RADIO TO_(RESUME|PAUSE)_OUTPUT\z/,                                      # resume, pause
  /\AGENERIC_EPS_RADIO GENERIC_EPS_SWITCH_CC with SWITCH_NUMBER 1, STATE 'ON'\z/,  # star tracker power on (power switch 1)
  /\AGENERIC_STAR_TRACKER_RADIO GENERIC_STAR_TRACKER_ENABLE_CC\z/,                # use star tracker
  /\AGENERIC_ADCS_RADIO GENERIC_ADCS_INERTIAL_QUATERNION_CC with (?!GNC_INER_QUAT1 -?0(\.0+)?, GNC_INER_QUAT2 -?0(\.0+)?, GNC_INER_QUAT3 -?0(\.0+)?, GNC_INER_QUAT4 -?0(\.0+)?\z)GNC_INER_QUAT1 -?(0(\.\d{1,9})?|1(\.0{1,9})?), GNC_INER_QUAT2 -?(0(\.\d{1,9})?|1(\.0{1,9})?), GNC_INER_QUAT3 -?(0(\.\d{1,9})?|1(\.0{1,9})?), GNC_INER_QUAT4 -?(0(\.\d{1,9})?|1(\.0{1,9})?)\z/,   # attitude target (inertial quaternion). All-zero components are not a rotation and are rejected
  /\AGENERIC_ADCS_RADIO GENERIC_ADCS_SET_MODE_CC with GNC_MODE '(SUNSAFE_MODE|INERTIAL_MODE)'\z/,   # pointing mode: sun pointing, inertial pointing
  /\ACFS_RADIO CF_TX_FILE with CLASS 0, KEEP 1, CHAN_NUM 0, PRIORITY 0, DEST_ID 21, SRCFILENAME '\/data\/([A-Za-z0-9_-]+\/)*[A-Za-z0-9_-]+(\.[A-Za-z0-9]+)?', DSTFILENAME '\/tmp\/nos3\/data\/[A-Za-z0-9_-]+(\.[A-Za-z0-9]+)?'\z/   # file downlink (unacknowledged mode, original kept)
].freeze
LOCK = Mutex.new   # one COSMOS script API connection is shared

def stamp
  Time.now.strftime('%H:%M:%S')
end

def handle(client)
  peer = client.peeraddr[3]
  line = Timeout.timeout(5) { client.gets }
  command = line.to_s.scrub('?').strip       # broken characters become ? : rejected by the allow list instead of breaking off with an exception
  return if command.empty?                   # flow probe (connects and closes)

  reply =
    if ALLOWED.any? { |re| re.match?(command) }
      begin
        LOCK.synchronize { cmd(command) }
        { ok: true, sent: command, at: stamp }
      rescue StandardError => e
        { ok: false, error: e.message.scrub('?').lines.first.to_s.strip, at: stamp }
      end
    else
      { ok: false, error: 'Command not in the allow list (only NOOP, telemetry enable · resume · stop, and the commands of the mission operations scenarios are accepted)', at: stamp }
    end
  puts "#{stamp} relay #{peer} #{command} -> #{reply[:ok] ? 'ok' : reply[:error]}"
  $stdout.flush
  client.puts(JSON.generate(reply))
rescue Timeout::Error, IOError, SystemCallError
  nil
ensure
  client.close unless client.closed?
end

server = TCPServer.new('0.0.0.0', PORT)
puts "#{stamp} relay COSMOS command relay started: TCP #{PORT}"
$stdout.flush
loop do
  client = server.accept
  Thread.new(client) { |c| handle(c) }
end
