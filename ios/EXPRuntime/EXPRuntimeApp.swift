import SwiftUI
import UniformTypeIdentifiers
import AVFAudio
import AudioToolbox

/// Whether the status bar shows: not in landscape, where the side panels' headers reach the screen's top (the iPad's
/// clock sat over "Rewind", 2026-11-13); an iPhone hides it there anyway.
final class StatusBar: ObservableObject {
    static let shared = StatusBar()
    @Published var hidden = false
}

@main
struct EXPRuntimeApp: App {
    var body: some Scene {
        WindowGroup { RootView() }
    }
}

struct RootView: View {
    @ObservedObject private var statusBar = StatusBar.shared
    var body: some View {
        // Every safe area ignored: the game view runs under the status bar and home indicator (its runtime keeps clear
        // of them, RuntimeController.frame's `insets`) and the keyboard is drawn over it.
        RuntimeView().background(Color.black.ignoresSafeArea()).ignoresSafeArea().statusBarHidden(statusBar.hidden)
    }
}

struct RuntimeView: UIViewControllerRepresentable {
    func makeUIViewController(context: Context) -> RuntimeController { RuntimeController() }
    func updateUIViewController(_ controller: RuntimeController, context: Context) {}
}

final class GameCanvasView: UIView, UIKeyInput {
    // The frame is a layer's contents, composited and scaled by Core Animation, not redrawn by the CPU in `draw(_:)`
    // (a 1536 x 2048 copy each frame). A frame that did not change is the same image and changes nothing.
    var image: CGImage? {
        didSet {
            guard image !== oldValue else { return }
            if image != nil, composedRoot != nil {        // a drawn picture again (the simulator check)
                composedRoot?.removeFromSuperlayer()
                composedRoot = nil
                shownSize = nil
                compositor.clear()
            }
            frameLayer.contents = image
            frameLayer.frame = viewport
        }
    }
    // Phase 4: the frame as Core Animation layers (NativeCanvas.compose, LayerCompositor), in the frame's pixels,
    // scaled into the viewport as the picture was.
    private let compositor = LayerCompositor()
    private var composedRoot: CALayer?
    private var shownSize: CGSize?
    func show(_ frame: ComposedFrame) {
        // One transaction for the new tree and its going up: `update` takes the layers a frame keeps (an unchanged
        // subtree: New Rules' arena canvas, its frame picture in it, still under SHS's "View tutorial?" choice) out of
        // the root on screen into the new root. Its own begin/commit, outermost here, sent that at once, and until this
        // one put the new root up the screen showed the old root without them: black where they were (iPad, 2026-11-20).
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        let root = compositor.update(frame)
        shownSize = frame.root.size
        if image != nil { image = nil }
        if composedRoot !== root {
            // The last root only while it is still the frame's: this frame may have taken it in as a piece (a frame
            // drawn over the one before), and removing it then would cut it out of the new tree.
            if let previous = composedRoot, previous.superlayer === frameLayer { previous.removeFromSuperlayer() }
            frameLayer.addSublayer(root)
            composedRoot = root
        }
        // Nothing but this frame's root under the frame layer (a former root left there by a frame that skipped it).
        for stale in frameLayer.sublayers ?? [] where stale !== root { stale.removeFromSuperlayer() }
        frameLayer.frame = viewport
        fitComposed()
        CATransaction.commit()
        if firstShown == nil { firstShown = CACurrentMediaTime() }
    }
    private(set) var firstShown: CFTimeInterval?     // (diagnostics: when a composited frame was first put up)
    /// The composited root put back on the frame layer and fitted again (the app became active: a launch through
    /// the developer tunnel showed nothing until the app went to the background and back, 2026-11-13).
    func refreshComposed() {
        guard let root = composedRoot else { return }
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        if root.superlayer !== frameLayer { frameLayer.addSublayer(root) }
        frameLayer.frame = viewport
        fitComposed()
        CATransaction.commit()
        setNeedsLayout()
    }
    /// What is on screen, for the runtime log (the black screen after a launch, 2026-11-13).
    func layerReport() -> [String: Any] {
        func rect(_ r: CGRect) -> [Double] { [r.minX, r.minY, r.width, r.height].map { Double($0) } }
        var report: [String: Any] = [
            "bounds": rect(bounds), "scale": Double(contentScaleFactor), "hidden": isHidden, "alpha": Double(alpha),
            "window": window != nil, "frame_layer": rect(frameLayer.frame),
            "frame_layer_parent": frameLayer.superlayer === layer, "frame_layer_sublayers": frameLayer.sublayers?.count ?? 0,
            "frame_layer_contents": frameLayer.contents != nil, "shown_size": shownSize.map { [Double($0.width), Double($0.height)] as Any } ?? NSNull(),
            "image": image != nil]
        if let root = composedRoot {
            report["root"] = ["bounds": rect(root.bounds), "position": [Double(root.position.x), Double(root.position.y)],
                              "scale": [Double(root.transform.m11), Double(root.transform.m22)],
                              "sublayers": root.sublayers?.count ?? 0, "on_frame_layer": root.superlayer === frameLayer,
                              "hidden": root.isHidden, "opacity": Double(root.opacity)] as [String: Any]
        }
        if let window = window {
            report["window_bounds"] = rect(window.bounds)
            report["scene_state"] = window.windowScene.map { $0.activationState.rawValue as Any } ?? NSNull()
        }
        return report
    }
    private func fitComposed() {
        guard let root = composedRoot, let size = shownSize, size.width > 0, size.height > 0 else { return }
        let v = viewport
        root.transform = CATransform3DMakeScale(v.width / size.width, v.height / size.height, 1)
    }
    private let frameLayer: CALayer = {
        let layer = CALayer()
        layer.actions = ["contents": NSNull(), "bounds": NSNull(), "position": NSNull(), "frame": NSNull()]
        layer.magnificationFilter = .linear
        layer.minificationFilter = .linear
        return layer
    }()
    override init(frame: CGRect) {
        super.init(frame: frame)
        setUp()
    }
    required init?(coder: NSCoder) {
        super.init(coder: coder)
        setUp()
    }
    // HD's story tree is a UIScrollView, zoomed with UIKit's own pinch: the same recognizer here, its steps sent to
    // the shared app (ios.Host pinch: SidePanels.zoom_tree about the fingers' midpoint, which carries the tree along).
    // Once it recognizes, UIKit cancels the first finger's touch (`touchesCancelled`), so that drag ends.
    private func setUp() {
        layer.addSublayer(frameLayer)
        addGestureRecognizer(UIPinchGestureRecognizer(target: self, action: #selector(pinched(_:))))
    }
    @objc private func pinched(_ pinch: UIPinchGestureRecognizer) {
        let phase: String
        switch pinch.state {
        case .began: phase = "began"
        case .changed: phase = "changed"
        case .ended, .cancelled, .failed: phase = "ended"
        default: return
        }
        let p = point(pinch.location(in: self))
        send?(["kind": "pinch", "phase": phase, "scale": Double(pinch.scale), "point": [p.x, p.y]])
        pinch.scale = 1                 // each step's own factor, not the gesture's running one
    }
    override func layoutSubviews() {
        super.layoutSubviews()
        frameLayer.frame = viewport
        fitComposed()
    }
    // A view that does not draw itself keeps a content scale of 1, which made `pixelSize` the view's points: the app
    // drew a 768 x 992 frame for the iPad mini's 1536 x 2048 screen, and everything looked soft. The screen's own
    // scale makes the frame one pixel per screen pixel, as SHS HD drew.
    override func didMoveToWindow() {
        super.didMoveToWindow()
        if let scale = window?.windowScene?.screen.scale { contentScaleFactor = scale }
    }
    var send: (([String: Any]) -> Void)?
    var scrollable = false
    var generation = 0
    private var touchGeneration = 0

    // The options' switches and volume sliders are UIKit's own, as SHS HD's were (subviews of its menus): each frame
    // names the controls the menus show, where (a switch's `right` edge, a slider's `left` and `right` track ends, and
    // their `middle`, in the frame's pixels), how big (`scale`: frame pixels per menu point, the card zooming open)
    // and how faded. Those not named are hidden. A change goes back as a `switch` or `slider` event: the app sets
    // that option as a tap or drag on the drawn one did, and the next frame confirms it or puts the control back.
    private var switches: [String: UISwitch] = [:]
    private var sliders: [String: UISlider] = [:]
    func placeControls(_ placed: [[String: Any]]) {
        let v = viewport, frame = frameSize
        let k = v.width / max(1, frame.width)        // view points per frame pixel
        var shown = Set<String>()
        func number(_ item: [String: Any], _ key: String) -> CGFloat? {
            (item[key] as? NSNumber).map { CGFloat($0.doubleValue) }
        }
        for item in placed {
            guard let kind = item["kind"] as? String, let key = item["key"] as? String,
                  let right = number(item, "right"), let middle = number(item, "middle"),
                  let scale = number(item, "scale") else { continue }
            let s = max(0.001, scale * k)
            let control: UIControl
            let size: CGSize
            if kind == "slider" {
                guard let left = number(item, "left"), let value = number(item, "value") else { continue }
                let slider = sliders[key] ?? makeSlider(key)
                control = slider
                // As wide as the drawn track once scaled (UIKit's thumb then travels the track's ends, as HD's).
                slider.transform = .identity
                size = CGSize(width: (right - left) * k / s, height: slider.intrinsicContentSize.height)
                if !slider.isTracking && abs(CGFloat(slider.value) - value) > 0.001 { slider.value = Float(value) }
            } else if kind == "switch" {
                guard let on = item["on"] as? Bool else { continue }
                let toggle = switches[key] ?? makeSwitch(key)
                control = toggle
                toggle.transform = .identity
                size = toggle.intrinsicContentSize
                if toggle.isOn != on && !toggle.isTracking { toggle.setOn(on, animated: true) }
            } else { continue }
            shown.insert(kind + ":" + key)
            control.transform = .identity
            control.bounds = CGRect(origin: .zero, size: size)
            control.transform = CGAffineTransform(scaleX: s, y: s)
            control.center = CGPoint(x: v.minX + right * k - size.width * s / 2, y: v.minY + middle * k)
            control.alpha = number(item, "alpha") ?? 1
            control.isHidden = false
        }
        for (key, control) in switches where !shown.contains("switch:" + key) { control.isHidden = true }
        for (key, control) in sliders where !shown.contains("slider:" + key) { control.isHidden = true }
    }
    private func makeSwitch(_ key: String) -> UISwitch {
        let control = UISwitch()
        control.accessibilityIdentifier = key
        control.isHidden = true
        control.addTarget(self, action: #selector(switchFlipped(_:)), for: .valueChanged)
        addSubview(control)
        switches[key] = control
        return control
    }
    private func makeSlider(_ key: String) -> UISlider {
        let control = UISlider()
        control.accessibilityIdentifier = key
        control.minimumValue = 0
        control.maximumValue = 1
        control.isContinuous = true         // the volume follows the thumb, its preview sound with it
        control.isHidden = true
        control.addTarget(self, action: #selector(sliderMoved(_:)), for: .valueChanged)
        addSubview(control)
        sliders[key] = control
        return control
    }
    @objc private func switchFlipped(_ control: UISwitch) {
        guard let key = control.accessibilityIdentifier else { return }
        send?(["kind": "switch", "key": key, "on": control.isOn])
    }
    @objc private func sliderMoved(_ control: UISlider) {
        guard let key = control.accessibilityIdentifier else { return }
        send?(["kind": "slider", "key": key, "value": Double(control.value)])
    }
    private var start: CGPoint?
    private var previous: CGPoint?
    private var dragging = false
    private var tracked: UITouch?       // the one finger the app follows (a second one is the pinch's)
    // SHS HD's name entry keyboard (`SHSUITextEntry::initTextEntry`'s UITextView): the name layout (keyboard type 6)
    // and a Done key (return type 9) that stays grey while the name is empty (`enablesReturnKeyAutomatically`).
    // `typed` is the name as far as this view knows: each frame brings the app's (`syncText`), and keys typed since
    // the frame was asked for are applied to it here at once, so Done follows each key.
    private(set) var typed = ""
    private(set) var edits = 0
    var hasText: Bool { !typed.isEmpty }
    var keyboardType: UIKeyboardType = .namePhonePad
    var enablesReturnKeyAutomatically = true
    func syncText(_ text: String?, editsSent: Int) {
        if edits == editsSent { typed = text ?? "" }
    }
    override var canBecomeFirstResponder: Bool { true }
    var autocorrectionType: UITextAutocorrectionType = .no
    var autocapitalizationType: UITextAutocapitalizationType = .none
    var returnKeyType: UIReturnKeyType = .done

    // The app's window in pixels: the frame Python draws. Normally the view's own pixel size (`pixelSize`), so the
    // frame fills the view one pixel per pixel; the simulator check keeps the app's default window.
    private var frameSize: CGSize {
        shownSize ?? image.map { CGSize(width: $0.width, height: $0.height) } ?? CGSize(width: 540, height: 720)
    }

    var pixelSize: CGSize {
        CGSize(width: (bounds.width * contentScaleFactor).rounded(), height: (bounds.height * contentScaleFactor).rounded())
    }

    private var viewport: CGRect {
        let frame = frameSize
        let scale = min(bounds.width / frame.width, bounds.height / frame.height)
        let size = CGSize(width: frame.width * scale, height: frame.height * scale)
        return CGRect(x: (bounds.width - size.width) / 2, y: (bounds.height - size.height) / 2,
                      width: size.width, height: size.height)
    }

    // Gestures are judged in the phone layout's 480 x 720 units, whatever the frame's size: the drag threshold and the
    // scroll step feel the same on every screen.
    private func units(_ distance: CGFloat) -> CGFloat { distance * 720 / max(1, viewport.height) }

    // A touch in the frame's pixels (the app's window coordinates; the shared app maps them to its own canvases).
    private func point(_ touch: UITouch) -> CGPoint { point(touch.location(in: self)) }
    private func point(_ p: CGPoint) -> CGPoint {
        let v = viewport, frame = frameSize
        return CGPoint(x: (p.x - v.minX) * frame.width / v.width, y: (p.y - v.minY) * frame.height / v.height)
    }

    // `time`: when UIKit saw the touch (ms of system uptime, CACurrentMediaTime's clock), not when the frame read it:
    // a flick's speed (momentum.py) comes from these, as UIScrollView's does.
    private func pointer(_ kind: String, _ p: CGPoint, _ touch: UITouch) {
        send?(["kind": kind, "point": [p.x, p.y], "generation": touchGeneration, "time": touch.timestamp * 1000])
    }
    override func touchesBegan(_ touches: Set<UITouch>, with event: UIEvent?) {
        if let old = tracked, old.phase == .ended || old.phase == .cancelled { tracked = nil }   // ended unseen
        guard tracked == nil, let touch = touches.first else { return }
        tracked = touch
        let p = point(touch)
        touchGeneration = generation
        start = p; previous = p; dragging = false
        if !scrollable { pointer("down", p, touch) }
    }
    override func touchesMoved(_ touches: Set<UITouch>, with event: UIEvent?) {
        guard let touch = tracked, touches.contains(touch), let first = start, let last = previous else { return }
        let p = point(touch)
        if scrollable {
            let scale = frameSize.height / max(1, viewport.height)      // frame pixels per view point
            if units(abs(p.y - first.y) / scale) > 8 { dragging = true }
            if dragging {
                send?(["kind": "scroll", "delta": units((p.y - last.y) / scale) / 52.5, "generation": touchGeneration])
            }
        } else { pointer("move", p, touch) }
        previous = p
    }
    override func touchesEnded(_ touches: Set<UITouch>, with event: UIEvent?) {
        guard let touch = tracked, touches.contains(touch), let first = start else { return }
        tracked = nil
        let p = point(touch)
        if scrollable && !dragging { pointer("down", first, touch); pointer("up", p, touch) }
        else if !scrollable { pointer("up", p, touch) }
        start = nil; previous = nil
    }
    override func touchesCancelled(_ touches: Set<UITouch>, with event: UIEvent?) {
        guard let touch = tracked, touches.contains(touch) else { return }
        send?(["kind": "cancel"]); start = nil; previous = nil; tracked = nil
    }
    func insertText(_ text: String) {
        if text == "\n" { send?(["kind": "key", "key": "return", "generation": generation]) }
        else {
            typed += text; edits += 1
            send?(["kind": "text", "text": text, "generation": generation])
        }
    }
    func deleteBackward() {
        if !typed.isEmpty { typed.removeLast() }
        edits += 1
        send?(["kind": "key", "key": "backspace", "generation": generation])
    }
}

// The reports' relay never sends one elsewhere: a network's filter does, and its page passed for the relay's thanks.
final class NoRedirects: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) {
        completionHandler(nil)
    }
}

final class NativeAudio: NSObject, AVAudioPlayerDelegate {
    private var soundData: [Int: Data] = [:]        // `sound_data`, by the Python sound's id
    private var sessionReady = false                // the audio session's category set and active
    /// After an interruption or a return to the foreground the session is set again with the next sound.
    func resetSession() { sessionReady = false }
    private var tracks: [String: AVAudioPlayer] = [:]
    private var pausedTracks: Set<String> = []
    private var sounds: [AVAudioPlayer] = []
    // pygame's music queue: a track's next cue (an intro's loop), started when the playing one ends.
    private var queued: [String: (player: AVAudioPlayer, loops: Int)] = [:]
    // Tracks whose queued cue is already scheduled on the audio clock for the moment the playing one ends
    // (`play(atTime:)`). Started from `audioPlayerDidFinishPlaying` instead, Day of Diss's loop came about half a
    // second after its intro (the files themselves meet with no silence): the callback arrives late, and a player
    // started then still has to spin up.
    private var scheduled: Set<String> = []
    private func scheduleQueued(_ track: String) {
        unscheduleQueued(track)
        guard let current = tracks[track], current.isPlaying, current.numberOfLoops == 0,
              let next = queued[track] else { return }
        next.player.numberOfLoops = next.loops
        next.player.volume = current.volume
        let remaining = max(0, current.duration - current.currentTime)
        if next.player.play(atTime: current.deviceCurrentTime + remaining) { scheduled.insert(track) }
    }
    private func unscheduleQueued(_ track: String) {
        guard scheduled.remove(track) != nil, let next = queued[track]?.player else { return }
        next.stop()
        next.currentTime = 0
        next.prepareToPlay()
    }
    /// A frame's commands. One that fails (a sound the iPad can't decode, or none allowed during a call) is skipped, as
    /// on the other platforms, and the rest go on. Returns what was skipped, for the app's log.
    func performEach(_ commands: [[String: Any]]) -> [String] {
        var skipped: [String] = []
        for command in commands {
            do { try perform([command]) } catch {
                skipped.append("\(command["kind"] as? String ?? "?"): \(error.localizedDescription)")
            }
        }
        return skipped
    }
    func perform(_ commands: [[String: Any]]) throws {
        for command in commands {
            guard let kind = command["kind"] as? String else { throw CanvasError(message: "Missing audio command") }
            let track = command["track"] as? String ?? (kind.hasPrefix("menu_") ? "menu" : "music")
            let action = kind.hasPrefix("menu_") ? "music_" + kind.dropFirst(5) : kind
            switch action {
            case "sound_data":
                // A sound's data, kept for the plays that name it (drawing.Mixer.effect): sent with each play, a drag
                // sound in the X360 puzzle cost two frames every time (2026-11-18).
                guard let id = (command["id"] as? NSNumber)?.intValue, let encoded = command["data"] as? String,
                      let data = Data(base64Encoded: encoded) else { throw CanvasError(message: "Invalid sound data") }
                soundData[id] = data
            case "sound_forget":
                if let id = (command["id"] as? NSNumber)?.intValue { soundData.removeValue(forKey: id) }
            case "music_load", "music_queue", "sound":
                if action == "music_load" {
                    // The new song's place, also if it can't be loaded: the old one must not play on for it.
                    unscheduleQueued(track)
                    tracks[track]?.stop(); tracks.removeValue(forKey: track); pausedTracks.remove(track)
                    queued.removeValue(forKey: track)
                }
                let data: Data
                if let id = (command["sound"] as? NSNumber)?.intValue {
                    guard let held = soundData[id] else { throw CanvasError(message: "Sound data not sent") }
                    data = held
                } else {
                    guard let encoded = command["data"] as? String, let decoded = Data(base64Encoded: encoded) else {
                        throw CanvasError(message: "Invalid audio data")
                    }
                    data = decoded
                }
                // The session once, and again after an interruption (resetSession): set at every sound, it held up
                // the frame each one started in.
                if !sessionReady {
                    try AVAudioSession.sharedInstance().setCategory(.ambient, mode: .default)
                    try AVAudioSession.sharedInstance().setActive(true)
                    sessionReady = true
                }
                let player = try AVAudioPlayer(data: data)
                player.delegate = self
                guard player.prepareToPlay() else { throw CanvasError(message: "Could not prepare audio playback") }
                if action == "music_load" {
                    tracks[track] = player
                } else if action == "music_queue" {
                    unscheduleQueued(track)
                    queued[track] = (player, (command["loops"] as? NSNumber)?.intValue ?? 0)
                    scheduleQueued(track)
                } else {
                    guard player.play() else { throw CanvasError(message: "Could not start sound playback") }
                    sounds.append(player)
                }
            case "music_play":
                guard let player = tracks[track] else { throw CanvasError(message: "Music has not been loaded") }
                player.numberOfLoops = (command["loops"] as? NSNumber)?.intValue ?? 0
                player.currentTime = (command["start"] as? NSNumber)?.doubleValue ?? 0
                guard player.play() else {
                    pausedTracks.insert(track)          // (tried again at the next resume)
                    throw CanvasError(message: "Could not start music playback")
                }
                pausedTracks.remove(track)
                scheduleQueued(track)
            case "music_pause":
                if let player = tracks[track], player.isPlaying {
                    unscheduleQueued(track)
                    player.pause()
                    pausedTracks.insert(track)
                }
            case "music_resume":
                if pausedTracks.contains(track), let player = tracks[track] {
                    guard player.play() else { throw CanvasError(message: "Could not resume music playback") }
                    pausedTracks.remove(track)
                    scheduleQueued(track)
                }
            case "music_stop":
                unscheduleQueued(track)
                tracks[track]?.stop(); tracks.removeValue(forKey: track); pausedTracks.remove(track)
                queued.removeValue(forKey: track)
            case "music_volume":
                let volume = (command["volume"] as? NSNumber)?.floatValue ?? 1
                tracks[track]?.volume = volume
                queued[track]?.player.volume = volume
            case "music_loops":
                tracks[track]?.numberOfLoops = (command["loops"] as? NSNumber)?.intValue ?? 0
                scheduleQueued(track)
            case "sounds_stop": sounds.forEach { $0.stop() }; sounds.removeAll()
            default: throw CanvasError(message: "Unsupported audio command")
            }
        }
    }
    func audioPlayerDidFinishPlaying(_ player: AVAudioPlayer, successfully flag: Bool) {
        sounds.removeAll { $0 === player }
        for (key, value) in tracks where value === player {
            // The intro has ended: its queued loop takes over the track, at the intro's volume. Scheduled, it is
            // already playing from the intro's last sample (scheduleQueued).
            guard let next = queued.removeValue(forKey: key) else { continue }
            let started = scheduled.remove(key) != nil && next.player.isPlaying
            tracks[key] = next.player
            if !started {
                next.player.numberOfLoops = next.loops
                next.player.volume = player.volume
                next.player.play()
            }
        }
        for (key, value) in tracks where key.hasPrefix("effect:") && value === player {
            tracks.removeValue(forKey: key)
            pausedTracks.remove(key)
        }
    }

    var playing: [String: Bool] {
        tracks.mapValues { $0.isPlaying }
    }

    var positions: [String: Int] {
        tracks.mapValues { max(0, Int($0.currentTime * 1000)) }
    }

    func verifyMenuPlaying() throws {
        guard tracks["menu"]?.isPlaying == true else { throw CanvasError(message: "Menu theme is not playing") }
    }

    func verifySoundPlaying() throws {
        guard sounds.contains(where: { $0.isPlaying }) else { throw CanvasError(message: "Click sound is not playing") }
    }

    func verifyEffectPlaying(_ track: String) throws {
        guard tracks[track]?.isPlaying == true else { throw CanvasError(message: "Script sound is not playing: \(track)") }
    }

    static func verify(_ encoded: String) throws {
        let audio = NativeAudio()
        defer { try? audio.perform([["kind": "music_stop"], ["kind": "menu_stop"]]) }
        try audio.perform([["kind": "music_load", "data": encoded], ["kind": "music_play", "start": 1.0, "loops": -1]])
        guard let story = audio.tracks["music"], story.isPlaying else { throw CanvasError(message: "Story audio did not start") }
        try audio.perform([["kind": "music_volume", "volume": 0.25]])
        guard story.volume == 0.25, audio.playing["music"] == true else {
            throw CanvasError(message: "Music fade changed the active stream or failed to set its volume")
        }
        try audio.perform([["kind": "music_volume", "volume": 1.0]])
        try audio.perform([["kind": "music_pause"]])
        guard audio.playing["music"] == false else { throw CanvasError(message: "Paused music reported itself playing") }
        let position = story.currentTime
        try audio.perform([["kind": "music_loops", "loops": 0]])
        guard audio.tracks["music"] === story, story.numberOfLoops == 0,
              story.currentTime == position, audio.positions["music"] == Int(position * 1000) else {
            throw CanvasError(message: "Changing repeat mode reset the music playhead")
        }
        try audio.perform([["kind": "music_loops", "loops": -1]])
        try audio.perform([["kind": "menu_load", "data": encoded], ["kind": "menu_play"]])
        try audio.verifyMenuPlaying()
        guard audio.tracks["music"] === story, !story.isPlaying, story.currentTime == position else {
            throw CanvasError(message: "Menu playback changed the paused story stream")
        }
        try audio.perform([["kind": "menu_pause"]])
        guard audio.tracks["menu"]?.isPlaying == false else { throw CanvasError(message: "Menu audio did not pause") }
        try audio.perform([["kind": "menu_resume"]])
        try audio.verifyMenuPlaying()
        try audio.perform([["kind": "menu_stop"], ["kind": "music_resume"]])
        // currentTime briefly includes output scheduling latency on resume.
        // Check the retained cue with tolerance, rather than exact clock equality.
        guard audio.tracks["menu"] == nil, audio.tracks["music"] === story,
              story.isPlaying, story.numberOfLoops == -1, abs(story.currentTime - position) < 0.5 else {
            throw CanvasError(message: "Story audio did not resume at its retained cue")
        }
        // Cross the actual end of the authored PCM in both modes. Merely
        // checking numberOfLoops would miss playback/transport regressions.
        for loops in [-1, 0] {
            try audio.perform([["kind": "music_play", "start": story.duration - 0.15, "loops": loops]])
            RunLoop.current.run(until: Date().addingTimeInterval(0.65))
            guard story.isPlaying == (loops == -1) else {
                throw CanvasError(message: "Music did not honor its repeat flag at the end of the track")
            }
        }
        story.stop() // A finished stream must not restart on a focus round trip.
        try audio.perform([["kind": "music_pause"], ["kind": "music_resume"]])
        guard !story.isPlaying else { throw CanvasError(message: "A stopped track restarted on resume") }
        try audio.perform([["kind": "music_load", "track": "effect:1", "data": encoded],
                           ["kind": "music_play", "track": "effect:1", "start": 0.75, "loops": 0],
                           ["kind": "music_pause", "track": "effect:1"]])
        guard let effect = audio.tracks["effect:1"], !effect.isPlaying,
              abs(effect.currentTime - 0.75) < 0.5, audio.tracks["music"] === story else {
            throw CanvasError(message: "Saved sound effect did not retain its independent playback position")
        }
        try audio.perform([["kind": "music_volume", "track": "effect:1", "volume": 0.5],
                           ["kind": "music_resume", "track": "effect:1"]])
        guard effect.isPlaying, effect.volume == 0.5 else {
            throw CanvasError(message: "Sound effect fade/resume failed")
        }
        try audio.perform([["kind": "music_stop", "track": "effect:1"]])
        guard audio.tracks["effect:1"] == nil else { throw CanvasError(message: "Stopped sound effect was retained") }
        // An intro runs into its queued loop when it ends (pygame's music.queue), which then repeats.
        try audio.perform([["kind": "music_play", "start": story.duration - 0.15, "loops": 0],
                           ["kind": "music_queue", "data": encoded, "loops": -1]])
        let handover = Date().addingTimeInterval(2)
        while audio.tracks["music"] === story && Date() < handover {
            RunLoop.current.run(until: Date().addingTimeInterval(0.05))
        }
        guard let loop = audio.tracks["music"], loop !== story, loop.isPlaying, loop.numberOfLoops == -1,
              audio.queued["music"] == nil else {
            throw CanvasError(message: "An intro did not run into its queued loop")
        }
        try audio.perform([["kind": "music_queue", "data": encoded, "loops": -1], ["kind": "music_stop"]])
        guard audio.tracks["music"] == nil, audio.queued["music"] == nil else {
            throw CanvasError(message: "Stopping the music kept its queued loop")
        }
    }
}

enum NativeVibration {
    static var available: Bool { UIDevice.current.userInterfaceIdiom == .phone }

    static func perform(_ count: Int, active: Bool, available: Bool,
                        play: (SystemSoundID) -> Void = AudioServicesPlayAlertSound) {
        guard active && available && count > 0 else { return }
        // Both original iOS games request this system alert, not a timed
        // Android vibration or a custom Taptic Engine pattern.
        for _ in 0..<count { play(kSystemSoundID_Vibrate) }
    }

    static func verify() throws {
        var alerts: [SystemSoundID] = []
        let record: (SystemSoundID) -> Void = { alerts.append($0) }
        perform(2, active: true, available: true, play: record)
        perform(1, active: false, available: true, play: record)
        perform(1, active: true, available: false, play: record)
        perform(0, active: true, available: true, play: record)
        guard alerts == [kSystemSoundID_Vibrate, kSystemSoundID_Vibrate] else {
            throw CanvasError(message: "Vibration did not honor device/activity gates or the native alert ID")
        }
    }
}

final class RuntimeController: UIViewController, UIDocumentPickerDelegate {
    private let canvas = GameCanvasView()
    private let engineQueue = DispatchQueue(label: "org.expruntime.engine", qos: .userInitiated)
    // Picked files are copied here, off the engine's queue, so frames (and the busy screen) keep running meanwhile.
    private let copyQueue = DispatchQueue(label: "org.expruntime.import-copy", qos: .userInitiated)
    private let renderer = NativeCanvas()
    // Frames are drawn here, in order, while the engine's queue runs Python for the next one: a frame takes the longer
    // of the two, not both. At most two wait (`rendering`), so the picture is never more than a frame behind.
    private let renderQueue = DispatchQueue(label: "org.expruntime.render", qos: .userInitiated)
    private var rendering = 0
    private let audio = NativeAudio()
    private let documents = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
    private var displayLink: CADisplayLink?
    private var events: [[String: Any]] = []
    private var requests: [[String: Any]] = []
    private var skippedSounds: [String] = []        // what couldn't be played, for the log: sent with the next request
    private var working = false
    private var started = false             // the first request has gone (with the canvas's size)
    private var running = true
    private var suspendedAt: CFTimeInterval?    // when `suspend` paused the runtime (the safety net in `frame`)
    // The view report in the runtime log (ios.Host: the black screen after a launch, 2026-11-13): often for the first
    // ten seconds, then every five, and at once after the app's activation changes.
    private let launchedAt = CACurrentMediaTime()
    private var frameCount = 0
    private var firstFrameAt: CFTimeInterval?
    private var lastReport: CFTimeInterval = 0
    private var reportNext = true
    private var startupLogo: UIView?            // the kiwi until the first frame (viewDidLoad)

    private func firstFrameShown() {
        guard let logo = startupLogo else { return }
        startupLogo = nil
        UIView.animate(withDuration: 0.2, animations: { logo.alpha = 0 }, completion: { _ in logo.removeFromSuperview() })
    }
    private var activityGeneration = 0
    private var failed = false
    private var lastFrame = CACurrentMediaTime()
    private var pickerKind: String?
    private var backgroundTask = UIBackgroundTaskIdentifier.invalid
    private var verifying = false
    private var verificationReport: [String: Any] = [:]
    private var verificationChecks: [String] = []
    // The name entry's alert (SHS HD's UIAlertView in `SHSUITextEntry::tick`), as a UIAlertController: shown while
    // the app has one (each frame's `alert`), its button sent back as an `alert` event (the drawn alert's OK).
    private var alert: UIAlertController?
    private var alertAnswered = false       // OK was tapped; frames asked for before it still name the alert
    private func showAlert(_ wanted: [String: Any]?) {
        guard let wanted = wanted else {
            alertAnswered = false
            if let shown = alert { alert = nil; shown.dismiss(animated: true) }
            return
        }
        guard alert == nil, !alertAnswered, presentedViewController == nil else { return }
        let shown = UIAlertController(title: wanted["title"] as? String, message: wanted["message"] as? String,
                                      preferredStyle: .alert)
        shown.addAction(UIAlertAction(title: wanted["button"] as? String ?? "OK", style: .default) { [weak self] _ in
            self?.alert = nil
            self?.alertAnswered = true
            self?.events.append(["kind": "alert"])
        })
        alert = shown
        present(shown, animated: true)
    }
    // The last frame's whole engine call and its drawing (ms), sent with the next frame for the runtime log's timings.
    private var engineMs = 0.0
    private var renderMs = 0.0

    // The canvas's sides, inset by the window's safe area (the hosted view ignores its own): an iPhone's notch.
    private var leadingEdge = NSLayoutConstraint()
    private var trailingEdge = NSLayoutConstraint()

    override func viewDidLayoutSubviews() {
        super.viewDidLayoutSubviews()
        let landscape = view.bounds.width > view.bounds.height
        if StatusBar.shared.hidden != landscape {
            DispatchQueue.main.async { StatusBar.shared.hidden = landscape }
        }
        let safe = view.window?.safeAreaInsets ?? .zero
        if leadingEdge.constant != safe.left { leadingEdge.constant = safe.left }
        if trailingEdge.constant != -safe.right { trailingEdge.constant = -safe.right }
    }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .black
        canvas.backgroundColor = view.backgroundColor
        canvas.isMultipleTouchEnabled = true     // the pinch's second finger (GameCanvasView follows only one)
        canvas.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(canvas)
        leadingEdge = canvas.leadingAnchor.constraint(equalTo: view.leadingAnchor)
        trailingEdge = canvas.trailingAnchor.constraint(equalTo: view.trailingAnchor)
        // Edge to edge at the top and bottom, as Android's: the art runs under the status bar and the home indicator,
        // and the runtime keeps what matters clear of them (each frame's `insets`, ios.Host.set_insets). The sides keep
        // the safe area (an iPhone's notch in landscape).
        NSLayoutConstraint.activate([
            canvas.topAnchor.constraint(equalTo: view.topAnchor),
            leadingEdge, trailingEdge,
            // The keyboard is drawn over the game, as HD's is (its name entry sits above it); tied to the keyboard's
            // top, the whole frame shrank into the space left above it.
            canvas.bottomAnchor.constraint(equalTo: view.bottomAnchor)
        ])
        canvas.send = { [weak self] event in self?.events.append(event) }
        // The kiwi while Python starts (its modules, the host, the first frame: 3-5 s of black on the iPad mini before
        // the game picker, 2026-11-13), gone with the first frame.
        if let path = Bundle.main.path(forResource: "kiwi", ofType: "png"), let kiwi = UIImage(contentsOfFile: path) {
            let logo = UIImageView(image: kiwi)
            logo.contentMode = .scaleAspectFit
            logo.translatesAutoresizingMaskIntoConstraints = false
            view.addSubview(logo)
            NSLayoutConstraint.activate([
                logo.centerXAnchor.constraint(equalTo: view.centerXAnchor),
                logo.centerYAnchor.constraint(equalTo: view.centerYAnchor),
                logo.widthAnchor.constraint(equalToConstant: 120), logo.heightAnchor.constraint(equalToConstant: 120)])
            startupLogo = logo
        }
        NotificationCenter.default.addObserver(self, selector: #selector(suspend), name: UIApplication.willResignActiveNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(resume), name: UIApplication.didBecomeActiveNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(memoryShort), name: UIApplication.didReceiveMemoryWarningNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(audioInterrupted(_:)), name: AVAudioSession.interruptionNotification, object: nil)
        verifying = ProcessInfo.processInfo.arguments.contains("--self-test")
        if verifying { requests.append(["operation": "verify"]) }
        displayLink = CADisplayLink(target: self, selector: #selector(frame))
        displayLink?.preferredFramesPerSecond = 60
        displayLink?.add(to: .main, forMode: .common)
        frame()
    }

    @objc private func suspend() {
        reportNext = true
        running = false
        suspendedAt = CACurrentMediaTime()
        activityGeneration += 1
        events.removeAll()
        canvas.resignFirstResponder()
        requests.append(["operation": "active", "active": false])
        if backgroundTask == .invalid {
            backgroundTask = UIApplication.shared.beginBackgroundTask(withName: "Save story progress") { [weak self] in self?.finishBackgroundTask() }
        }
        frame()
    }
    private func finishBackgroundTask() {
        if backgroundTask != .invalid { UIApplication.shared.endBackgroundTask(backgroundTask); backgroundTask = .invalid }
    }
    @objc private func resume() {
        audio.resetSession()            // (the system may have let the session go meanwhile)
        reportNext = true
        canvas.refreshComposed()
        activityGeneration += 1
        running = true
        suspendedAt = nil
        lastFrame = CACurrentMediaTime()
        requests.append(["operation": "active", "active": true])
        frame()
    }
    /// iOS is short of memory: the runtime lets its kept pictures go (ios.Host, `memory`) before the next frame.
    @objc private func memoryShort() {
        if !requests.contains(where: { $0["operation"] as? String == "memory" }) { requests.append(["operation": "memory"]) }
    }
    @objc private func audioInterrupted(_ note: Notification) {
        guard let type = note.userInfo?[AVAudioSessionInterruptionTypeKey] as? UInt else { return }
        audio.resetSession()
        if type == AVAudioSession.InterruptionType.began.rawValue { suspend() }
        else if UIApplication.shared.applicationState == .active { resume() }
    }

    @objc private func frame() {
        // Paused, yet the app is in front again (iPad, 2026-11-19: an audio interruption's end, or the return to the
        // foreground, never came, and the app sat on its last frame with every tap ignored until iOS closed it): carry
        // on as a return to the foreground does. A second's grace keeps a real move to the background (whose
        // willResignActive comes while the state still reads active) from resuming at once.
        if !running, let since = suspendedAt, UIApplication.shared.applicationState == .active,
           CACurrentMediaTime() - since > 1 {
            resume()
            return
        }
        guard !working, !failed, rendering < 2, running || !requests.isEmpty else { return }
        // The app starts once the canvas has its size: the first frame's size picks the menus' scale (ios.Host).
        if !verifying && !started && canvas.pixelSize.width < 320 { return }
        started = true
        working = true
        let now = CACurrentMediaTime()
        let operation: [String: Any]
        if !requests.isEmpty { operation = requests.removeFirst() }
        else {
            let elapsed = Int((now - lastFrame) * 1000)
            operation = ["operation": "frame", "elapsed": elapsed, "events": events]
            events.removeAll()
            lastFrame += Double(elapsed) / 1000
        }
        if operation["operation"] as? String != "frame" { lastFrame = now }
        var body = operation.merging(["audio_playing": audio.playing, "audio_positions": audio.positions,
                                      "vibration_available": NativeVibration.available]) { _, value in value }
        body["timing"] = ["engine_ms": engineMs, "render_ms": renderMs]
        if !skippedSounds.isEmpty { body["skipped_sounds"] = skippedSounds; skippedSounds.removeAll() }
        body["now"] = now * 1000         // the touches' clock (their `time`), for momentum.py
        frameCount += 1
        if firstFrameAt == nil { firstFrameAt = now }
        let sinceLaunch = now - launchedAt
        if reportNext || (sinceLaunch < 10 && frameCount % 15 == 1) || now - lastReport >= 5 {
            reportNext = false
            lastReport = now
            var report = canvas.layerReport()
            report["since_launch"] = sinceLaunch
            report["frames"] = frameCount
            report["app_state"] = UIApplication.shared.applicationState.rawValue
            report["running"] = running
            report["rendering"] = rendering
            report["first_frame"] = firstFrameAt.map { ($0 - launchedAt) as Any } ?? NSNull()
            report["first_shown"] = canvas.firstShown.map { ($0 - launchedAt) as Any } ?? NSNull()
            body["view_report"] = report
        }
        // The window's own safe area (the hosted view ignores it, so its own insets are zero).
        let tall = canvas.bounds.height, safe = view.window?.safeAreaInsets ?? .zero
        if tall > 0 {
            body["insets"] = ["top": Double(safe.top / tall), "bottom": Double(safe.bottom / tall)]
        }
        body["pixels_per_point"] = Double(canvas.contentScaleFactor)
        // The app draws at the view's own pixel size (the iPad mini's 1536 x 2048), not a stretched 540 x 720 frame.
        // The simulator check keeps the app's default window: its taps are placed for that size.
        let pixels = canvas.pixelSize
        if !verifying && pixels.width >= 320 && pixels.height >= 320 {
            body["size"] = [Int(pixels.width), Int(pixels.height)]
        }
        let request = body
        let editsSent = canvas.edits           // keys typed after this go with the next frame (syncText)
        let directory = documents.path
        let renderer = self.renderer
        let feedbackGeneration = activityGeneration
        // The simulator check draws each frame before its result is handled: its captures and checks read that image.
        let drawsInline = verifying
        engineQueue.async {
            let began = CACurrentMediaTime()
            let response: Result<([String: Any], CGImage?), Error>
            var drawing: [String: Any]?
            do {
                let input = String(data: try JSONSerialization.data(withJSONObject: request), encoding: .utf8)!
                let output = try PythonBridge().request(input, directory: directory)
                guard let result = try JSONSerialization.jsonObject(with: Data(output.utf8)) as? [String: Any] else {
                    throw CanvasError(message: "Invalid runtime response")
                }
                if let fixture = result["drawing_test"] as? [String: Any] { try NativeCanvas.verify(fixture) }
                // A frame of layers composited as a device shows them (phase 4), on the main thread as layers are.
                if let fixture = result["composite_test"] as? [String: Any] {
                    try DispatchQueue.main.sync { try NativeCanvas.verifyComposed(fixture) }
                }
                if drawsInline {
                    let image = try (result["frame"] as? [String: Any]).map { try renderer.render($0) }
                    response = .success((result, image))
                } else {
                    drawing = result["frame"] as? [String: Any]
                    response = .success((result, nil))
                }
            } catch { response = .failure(error) }
            // Queued before the drawing below can finish, so the main queue counts it (`rendering`) before it ends.
            let drawn = drawing
            // A frame's UIKit controls go up with its picture, when the render queue has drawn it: placed as the
            // result came, they ran a frame or more ahead of the sliding and zooming cards (more so at Retina).
            var framedControls: [[String: Any]]?
            if drawn != nil, case .success(let (result, _)) = response {
                framedControls = result["controls"] as? [[String: Any]]
            }
            let controls = framedControls
            let spent = (CACurrentMediaTime() - began) * 1000
            DispatchQueue.main.async {
                self.working = false
                self.engineMs = spent
                if drawn != nil { self.rendering += 1 }
                if operation["operation"] as? String == "active", operation["active"] as? Bool == false { self.finishBackgroundTask() }
                switch response {
                case .success(let (result, image)):
                    if let image = image { self.canvas.image = image; self.firstFrameShown() }
                    self.canvas.generation = result["generation"] as? Int ?? 0
                    self.canvas.scrollable = result["scrollable"] as? Bool ?? false
                    if drawn == nil, let placed = result["controls"] as? [[String: Any]] { self.canvas.placeControls(placed) }
                    self.canvas.syncText(result["text"] as? String, editsSent: editsSent)
                    self.showAlert(result["alert"] as? [String: Any])
                    if self.running && result["keyboard"] as? Bool == true && self.alert == nil {
                        self.canvas.becomeFirstResponder()
                    } else { self.canvas.resignFirstResponder() }
                    NativeVibration.perform(result["vibrations"] as? Int ?? 0,
                                            active: self.running && feedbackGeneration == self.activityGeneration
                                                && UIApplication.shared.applicationState == .active,
                                            available: NativeVibration.available)
                    do {
                        if result["vibration_test"] as? Bool == true {
                            try NativeVibration.verify()
                            self.verificationChecks.append("Native vibration alert routing and device/activity gates (hardware not measured)")
                        }
                        if let fixture = result["audio_test"] as? String {
                            try NativeAudio.verify(fixture)
                            self.verificationChecks.append("Native audio looping, one-shot completion, in-place repeat/volume changes, playback positions, independent menu stream, pause and resume, an intro into its queued loop")
                        }
                        let skipped = self.audio.performEach(result["audio"] as? [[String: Any]] ?? [])
                        if let first = skipped.first {
                            if self.verifying { throw CanvasError(message: first) }
                            // (never a request of its own: those go before any frame, and a song asked for again each
                            // time held the time and the taps back for good. Audit FXT-1)
                            self.skippedSounds = Array((self.skippedSounds + skipped).suffix(20))
                        }
                        if result["verify_menu_audio"] as? Bool == true { try self.audio.verifyMenuPlaying() }
                        if result["verify_click_audio"] as? Bool == true { try self.audio.verifySoundPlaying() }
                        if let track = result["verify_effect_audio"] as? String { try self.audio.verifyEffectPlaying(track) }
                    }
                    catch { self.showError("Audio: \(error.localizedDescription)", fatal: false); return }
                    // Copying, importing or preparing episodes (the app's busy screen): the iPad must not auto-lock
                    // and suspend the work. Auto-lock comes back once the app is idle (the main menu, ready).
                    let keepAwake = result["busy"] as? Bool == true
                    if UIApplication.shared.isIdleTimerDisabled != keepAwake {
                        UIApplication.shared.isIdleTimerDisabled = keepAwake
                    }
                    if let picker = result["picker"] as? String { self.pick(picker) }
                    if let file = result["export"] as? String { self.giveCopy(URL(fileURLWithPath: file)) }
                    if let link = result["open_url"] as? String, let url = URL(string: link) {
                        UIApplication.shared.open(url)
                    }
                    if let request = result["update_request"] as? [String: Any] {
                        self.fetchRelease(request)
                    }
                    if let request = result["report_request"] as? [String: Any] {
                        self.sendReport(request)
                    }
                    if self.verifying && result["status"] as? String == "passed" { self.verifyPresentation(result) }
                    if self.verifying && operation["operation"] as? String != "verify" {
                        if let check = result["verification_check"] as? String {
                            self.verificationChecks.append(check)
                            if let game = result["game"] as? String, let image = image {
                                let capture = check.contains("original playback") ? game
                                    : check.contains("shared main menu") ? "\(game)-menu"
                                    : check.contains("football scoreboard") ? "\(game)-football"
                                    : check.contains("word grid projection") ? "\(game)-word-grid"
                                    : check.contains("timed word choices") ? "\(game)-word-choices"
                                    : check.contains("orange gear held") ? "\(game)-gear-held"
                                    : check.contains("pause centered zoom") ? "\(game)-pause-zoom"
                                    : check.contains("scene badge within") ? "\(game)-scene-badge"
                                    : check.contains("original classroom quiz hints") ? "\(game)-classroom-hints"
                                    : check.contains("pause held selection") ? "\(game)-pause-held"
                                    : check.contains("grid tile fragments") ? "\(game)-grid-fragments"
                                    : check.contains("solid grid tile flip") ? "\(game)-grid-flip"
                                    : check.contains("word choice hints") ? "\(game)-word-held"
                                    : check.contains("Yes/No update prompt") ? "\(game)-update"
                                    : check.contains("project link") ? "\(game)-about" : nil
                                if let capture = capture {
                                    try? UIImage(cgImage: image).pngData()?.write(to: self.documents.appendingPathComponent("ios-content-\(capture).png"))
                                }
                            }
                        }
                        if result["verification_done"] as? Bool == true {
                            self.verifying = false
                            self.verificationReport["checks"] = self.verificationChecks
                            self.verificationReport["status"] = "passed"
                            try? JSONSerialization.data(withJSONObject: self.verificationReport, options: [.prettyPrinted, .sortedKeys])
                                .write(to: self.documents.appendingPathComponent("ios-presentation-verification.json"), options: .atomic)
                            if let image = image {
                                try? UIImage(cgImage: image).pngData()?.write(to: self.documents.appendingPathComponent("ios-chooser.png"))
                            }
                        } else if (operation["operation"] as? String)?.hasPrefix("verify_") == true {
                            self.requests.append(["operation": "verify_next"])
                        }
                    }
                case .failure(let error): self.showError(error.localizedDescription, fatal: true)
                }
                if !self.requests.isEmpty { self.frame() }
            }
            guard let drawn = drawn else { return }
            self.renderQueue.async {
                let began = CACurrentMediaTime()
                let rendered = Result { try renderer.compose(drawn) }
                let spent = (CACurrentMediaTime() - began) * 1000
                DispatchQueue.main.async {
                    self.rendering -= 1
                    self.renderMs = spent
                    switch rendered {
                    case .success(let composed):
                        self.canvas.show(composed)
                        self.firstFrameShown()
                        if let placed = controls { self.canvas.placeControls(placed) }
                    case .failure(let error): self.showError(error.localizedDescription, fatal: true)
                    }
                    if !self.requests.isEmpty { self.frame() }
                }
            }
        }
    }

    private func fetchRelease(_ parameters: [String: Any]) {
        guard let address = parameters["url"] as? String, let url = URL(string: address),
              url.scheme == "https", url.host == "api.github.com" else { return }
        let timeout = Double(parameters["timeout"] as? Int ?? 8)
        let limit = parameters["max_bytes"] as? Int ?? 1_048_576
        let configuration = URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest = timeout
        configuration.timeoutIntervalForResource = timeout
        configuration.urlCache = nil
        let session = URLSession(configuration: configuration)
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: timeout)
        for (key, value) in parameters["headers"] as? [String: String] ?? [:] {
            request.setValue(value, forHTTPHeaderField: key)
        }
        session.dataTask(with: request) { [weak self] data, response, error in
            var payload: String?
            if error == nil, (response as? HTTPURLResponse)?.statusCode == 200,
               let data = data, data.count <= limit {
                payload = String(data: data, encoding: .utf8)
            }
            session.finishTasksAndInvalidate()
            let result: [String: Any] = ["operation": "update_result", "payload": payload.map { $0 as Any } ?? NSNull()]
            DispatchQueue.main.async {
                guard let self = self, !self.failed else { return }
                self.requests.append(result)
            }
        }.resume()
    }

    // Report a Problem's Send (problem_report.py): the report, or a story's file (`file`: its path) after it, goes to the
    // project's relay, and the reply's status and first words back.
    private func sendReport(_ parameters: [String: Any]) {
        let finish: (Int?, String) -> Void = { [weak self] status, text in
            DispatchQueue.main.async {
                guard let self = self, !self.failed else { return }
                self.requests.append(["operation": "report_result", "status": status.map { $0 as Any } ?? NSNull(), "text": text])
            }
        }
        guard let address = parameters["url"] as? String, let url = URL(string: address), url.scheme == "https",
              parameters["body"] is String || parameters["file"] is String else { finish(nil, ""); return }
        let timeout = Double(parameters["timeout"] as? Int ?? 25)
        let configuration = URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest = min(timeout, 60)     // (between one packet and the next)
        configuration.timeoutIntervalForResource = timeout
        let session = URLSession(configuration: configuration, delegate: NoRedirects(), delegateQueue: nil)
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: min(timeout, 60))
        for (key, value) in parameters["headers"] as? [String: String] ?? [:] {
            request.setValue(value, forHTTPHeaderField: key)
        }
        let done: (Data?, URLResponse?, Error?) -> Void = { data, response, _ in
            session.finishTasksAndInvalidate()
            finish((response as? HTTPURLResponse)?.statusCode, String(decoding: (data ?? Data()).prefix(64), as: UTF8.self))
        }
        if let file = parameters["file"] as? String {
            request.httpMethod = "PUT"
            session.uploadTask(with: request, fromFile: URL(fileURLWithPath: file), completionHandler: done).resume()
        } else {
            request.httpMethod = "POST"
            request.httpBody = Data((parameters["body"] as? String ?? "").utf8)
            session.dataTask(with: request, completionHandler: done).resume()
        }
    }

    private func showError(_ message: String, fatal: Bool) {
        if fatal || verifying { failed = true; finishBackgroundTask() }
        if fatal { UIApplication.shared.isIdleTimerDisabled = false }     // a stopped runtime is never busy
        guard presentedViewController == nil else { return }
        if !fatal && !verifying { suspend() }
        let alert = UIAlertController(title: fatal ? "Runtime stopped" : "Audio unavailable", message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "OK", style: .default) { [weak self] _ in
            if !fatal && self?.verifying == false { self?.resume() }
        })
        present(alert, animated: true)
        if verifying {
            let report: [String: Any] = ["status": "failed", "platform": "ios", "error": message, "checks": verificationChecks]
            try? JSONSerialization.data(withJSONObject: report).write(to: documents.appendingPathComponent("ios-presentation-verification.json"), options: .atomic)
        }
    }

    private func pick(_ kind: String) {
        pickerKind = kind
        // File providers can initially report an IPA/EXP as an opaque item.
        // Let the shared importer validate extensions and archive contents.
        let types: [UTType] = kind == "library" ? [.folder] : [.item]
        let picker = UIDocumentPickerViewController(forOpeningContentTypes: types, asCopy: false)
        picker.allowsMultipleSelection = kind == "episodes" || kind == "apk"
        picker.delegate = self
        present(picker, animated: true)
    }

    // Back Up Progress's Save a Copy: iOS asks where the copy goes, and makes it.
    private func giveCopy(_ file: URL) {
        pickerKind = nil                        // (nothing comes back in: documentPicker stops there)
        let picker = UIDocumentPickerViewController(forExporting: [file], asCopy: true)
        picker.delegate = self
        present(picker, animated: true)
    }

    func documentPicker(_ controller: UIDocumentPickerViewController, didPickDocumentsAt urls: [URL]) {
        guard let kind = pickerKind else { return }
        let documents = self.documents
        let scopes = urls.map { $0.startAccessingSecurityScopedResource() }
        // The app shows "Copying ..." until the copy below ends in an import or a message (a 1 GB zip takes a while;
        // the screen used to stay frozen on the page the picker was opened from).
        requests.append(["operation": "import_copying", "kind": kind, "names": urls.map { $0.lastPathComponent }])
        frame()
        copyQueue.async {
            let result: Result<[String], Error>
            let parent = documents.appendingPathComponent(kind == "library" ? "SHSHD Runtime/libraries/imported" : "Imports")
                .appendingPathComponent(UUID().uuidString)
            do {
                try FileManager.default.createDirectory(at: parent, withIntermediateDirectories: true)
                var paths: [String] = []
                for (index, url) in urls.enumerated() {
                    // Coordinate iCloud downloads; keep the original basename for catalogs.
                    let destination = parent.appendingPathComponent("\(index)", isDirectory: true).appendingPathComponent(url.lastPathComponent)
                    try FileManager.default.createDirectory(at: destination.deletingLastPathComponent(), withIntermediateDirectories: true)
                    var coordinationError: NSError?
                    var copyingError: Error?
                    NSFileCoordinator().coordinate(readingItemAt: url, options: .withoutChanges, error: &coordinationError) { source in
                        do { try FileManager.default.copyItem(at: source, to: destination) }
                        catch { copyingError = error }
                    }
                    if let error = coordinationError ?? copyingError as NSError? { throw error }
                    paths.append(destination.path)
                }
                result = .success(paths)
            } catch {
                result = .failure(error)
                try? FileManager.default.removeItem(at: parent)     // (what was copied before the one that failed)
            }
            for (url, scoped) in zip(urls, scopes) where scoped { url.stopAccessingSecurityScopedResource() }
            DispatchQueue.main.async {
                switch result {
                case .success(let paths): self.requests.append(["operation": "import", "kind": kind, "paths": paths])
                case .failure(let error): self.requests.append(["operation": "message", "text": error.localizedDescription])
                }
                self.frame()
            }
        }
    }

    private func verifyPresentation(_ core: [String: Any]) {
        verificationReport = core
        verificationChecks = (core["checks"] as? [String] ?? []) + ["Native CoreGraphics pixels: orientation, clipping, scale, rotation, alpha, background panning, dialogue-box growth, portrait housing, expression fades, intersecting depth and pause sepia", "Composited layers: fills, blits, alpha, stretching, clipping and nesting match the drawn pixels"]
        requests.append(["operation": "verify_start"])
    }
}
