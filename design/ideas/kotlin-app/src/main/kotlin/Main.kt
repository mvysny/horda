import io.qt.QtUtilities
import io.qt.core.QEvent
import io.qt.core.QLibraryInfo
import io.qt.core.QMetaObject
import io.qt.core.QObject
import io.qt.core.QTimer
import io.qt.core.QUrl
import io.qt.core.Qt
import io.qt.gui.QFont
import io.qt.webengine.core.QWebEnginePage
import io.qt.webengine.widgets.QWebEngineView
import io.qt.widgets.QApplication
import io.qt.widgets.QMainWindow
import io.qt.widgets.QSplitter
import java.io.File
import java.io.FileOutputStream

fun log(text: String) = println("APP $text")

/** A page whose new windows are Kotlin's to decide: Chromium calls the override. */
class Page(private val name: String) : QWebEnginePage() {
    override fun createWindow(type: WebWindowType): QWebEnginePage? {
        log("$name: createWindow $type")
        return null
    }
}

class View(name: String, url: String) : QWebEngineView() {
    private val page = Page(name)
    init {
        setPage(page)
        page.loadFinished.connect(QMetaObject.Slot1<Boolean> { ok -> log("$name: loaded=$ok title=${page.title()}") })
        load(QUrl(url))
    }
}

class CountingFilter : QObject() {
    var events = 0L
    override fun eventFilter(watched: QObject?, event: QEvent?): Boolean {
        events++
        return false
    }
}

class Window : QMainWindow() {
    val pages = listOf(
        View("wikipedia", "https://en.wikipedia.org/wiki/Terminal_emulator"),
        View("vscode", "https://vscode.dev/"),
    )
    val shell = QTermWidget(ownShell = true)
    val fed = QTermWidget(ownShell = false)
    private val filter = CountingFilter()
    private val poll = QTimer(this)

    init {
        val top = QSplitter().apply { pages.forEach(::addWidget) }
        val bottom = QSplitter().apply { addWidget(shell.widget); addWidget(fed.widget) }
        setCentralWidget(QSplitter(Qt.Orientation.Vertical).apply {
            addWidget(top); addWidget(bottom); setSizes(listOf(560, 340))
        })
        listOf(shell, fed).forEach { it.setFont(QFont("Noto Sans Mono", 10)) }
        var titles = 0
        shell.onSignal("titleChanged()") { log("shell: titleChanged ${++titles}") }
        shell.onSignal("finished()") { log("shell: finished") }
        poll.timeout.connect(::command)
        poll.start(100)
    }

    /** What the driver outside asks for, a line in a file. */
    private fun command() {
        val file = File("/tmp/command")
        if (!file.exists()) return
        val words = file.readText().trim().split(" ", limit = 2)
        file.delete()
        when (words[0]) {
            "shot" -> log("shot ${grab().save(words[1])}")
            "focuspage" -> { pages[0].setFocus(); log("page focus, ${QApplication.focusWidget()?.javaClass?.simpleName}") }
            "focus" -> shell.widget.setFocus()
            "size" -> log("shell ${shell.columns}x${shell.lines}, fed ${fed.columns}x${fed.lines}")
            "send" -> shell.send(words[1] + "\r")
            "text" -> log("shell text: " + shell.text().lines().filter(String::isNotBlank).takeLast(6))
            "feed" -> FileOutputStream("/proc/self/fd/${fed.slaveFd}").use {
                it.write("\u001b[1;32mgreen\u001b[0m and \u001b[44m blue \u001b[0m, ▛▀▜ from Kotlin\r\n".toByteArray())
            }
            "fedtext" -> log("fed text: " + fed.text().trim())
            "open" -> pages[0].page()!!.runJavaScript("window.open('https://example.com/')")
            "gc" -> { repeat(5) { System.gc() }; log("gc done") }
            "filter" -> QApplication.instance()!!.installEventFilter(filter).also { log("filter on") }
            "events" -> log("filter saw ${filter.events} events")
            "throw" -> error("thrown in a slot")
            "quit" -> close()
        }
    }
}

fun main(args: Array<String>) {
    QtUtilities.initializePackage("io.qt.webengine.widgets")
    QApplication.initialize(args)
    val window = Window()
    window.resize(1400, 900)
    window.show()
    log("shown after ${ProcessHandle.current().info().startInstant().get().until(java.time.Instant.now()).toMillis()} ms")
    log("Qt ${QLibraryInfo.version()}, platform ${io.qt.gui.QGuiApplication.platformName()}")
    QApplication.exec()
    log("exec ended")
    QApplication.shutdown()
}
