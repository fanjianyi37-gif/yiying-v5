import AppKit
import Foundation

// All three directories (runtime, product, bin) move together with this bundle.
private let resources = Bundle.main.resourceURL!
private let python = resources.appendingPathComponent("runtime/bin/python3.11")
private let entry = resources.appendingPathComponent("product/launcher.py")
private let port = ProcessInfo.processInfo.environment["YIYING_PORT"] ?? "18630"
private let home = "http://127.0.0.1:" + port + "/"

func request(_ action: String) -> (Int32, String) {
    let job = Process(), pipe = Pipe()
    job.currentDirectoryURL = resources
    job.executableURL = python
    job.arguments = ["-B", "-s", "-E", "-X", "utf8", entry.path, action]
    job.standardOutput = pipe
    job.standardError = pipe
    job.standardInput = FileHandle.nullDevice
    do {
        try job.run()
        pipe.fileHandleForWriting.closeFile()
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        job.waitUntilExit()
        return (job.terminationStatus, String(decoding:data,as:UTF8.self))
    } catch {
        return (1, "运行组件无法启动，请核对应用是否完整。\n" + error.localizedDescription)
    }
}
let flags = CommandLine.arguments
if let direct = ["check","status","stop"].first(where: {flags.contains("--"+$0)}) {
    let (rc,text) = request(direct)
    print(text,terminator:"")
    exit(rc)
}
class Controller: NSObject, NSApplicationDelegate {
    private var item: NSStatusItem?
    private var busy = false
    private var ready = false
    private var menu: NSMenu!
    private func installMenu(_ label:String){
        menu = NSMenu()
        menu.addItem(withTitle: label, action: nil, keyEquivalent: "")
        menu.addItem(.separator())
        for (title, selector) in [("打开账号工作台",#selector(showStudio)), ("打开单品工作台",#selector(showProducts)),("打开细节片场",#selector(showDetail)),("停止并退出衣映",#selector(quit))]{
            let button = menu.addItem(withTitle: title,action:selector,keyEquivalent:"")
            button.target = self
        }
        self.item?.menu = menu
    }
    func applicationDidFinishLaunching(_ notification: Notification) {
        item = NSStatusBar.system.statusItem(withLength:NSStatusItem.variableLength)
        item?.button?.title = "衣映"
        item?.button?.toolTip = "衣映第四版 · 本地工作台"
        installMenu("正在准备本机资料…")
        showStudio()
    }
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        showStudio()
        return true
    }
    private func alert(_ title:String,_ body:String) {
        NSApp.activate(ignoringOtherApps:true)
        let box = NSAlert()
        box.messageText = title
        box.informativeText = String(body.suffix(720))
        box.addButton(withTitle:"知道了")
        box.runModal()
    }
    private func handle(_ action:String, page:String="") {
        if busy { return }
        busy = true
        installMenu(action=="stop" ? "正在安全停止…" : "正在准备本机资料…")
        DispatchQueue.global(qos:.userInitiated).async {
            let (rc,message) = request(action)
            DispatchQueue.main.async {
                self.busy = false
                if rc != 0 {
                    self.installMenu("请检查工作台状态")
                    self.alert(action=="stop" ? "暂未停止工作台" : "工作台暂时无法打开", message)
                    if !self.ready && action=="stop" { NSApp.terminate(nil) }
                    return
                }
                if action=="stop" {
                    self.ready = false
                    NSApp.terminate(nil)
                } else {
                    self.ready = true
                    self.installMenu("本机运行中 · \(port)")
                    if !NSWorkspace.shared.open(URL(string:home+page)!) {
                        self.alert("请在浏览器中打开",home+page)
                    }
                }
            }
        }
    }
    @objc func showStudio(){ handle("check") }
    @objc func showDetail(){ handle("check",page:"details") }
    @objc func showProducts(){ handle("check",page:"products") }
    @objc func quit(){ handle("stop") }
}
let app = NSApplication.shared
let controller = Controller()
app.delegate = controller
app.setActivationPolicy(.accessory)
app.run()
