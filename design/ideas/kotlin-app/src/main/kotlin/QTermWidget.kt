import io.qt.QNativePointer
import io.qt.core.QBuffer
import io.qt.core.QIODeviceBase
import io.qt.core.QMetaObject
import io.qt.gui.QFont
import io.qt.widgets.QWidget
import java.lang.foreign.Arena
import java.lang.foreign.FunctionDescriptor
import java.lang.foreign.Linker
import java.lang.foreign.MemoryLayout
import java.lang.foreign.MemorySegment
import java.lang.foreign.SymbolLookup
import java.lang.foreign.ValueLayout.ADDRESS
import java.lang.foreign.ValueLayout.JAVA_BOOLEAN
import java.lang.foreign.ValueLayout.JAVA_INT
import java.lang.foreign.ValueLayout.JAVA_LONG
import java.lang.invoke.MethodHandle

/** qtermwidget through Java's FFM API: the same mangled symbols that Horda calls through ctypes. */
class QTermWidget(ownShell: Boolean) {
    private val self: MemorySegment
    val widget: QWidget
    val slaveFd: Int

    init {
        val part = CREATE.invokeWithArguments(MemorySegment.NULL, if (ownShell) 1 else 0) as MemorySegment
        // "offset to top": from the QTermWidgetInterface part to the whole object.
        val vtable = part.reinterpret(8).get(ADDRESS, 0)
        val offset = MemorySegment.ofAddress(vtable.address() - 16).reinterpret(8).get(JAVA_LONG, 0)
        self = MemorySegment.ofAddress(part.address() + offset)
        widget = QNativePointer.fromNative(self.address()).`object`(QWidget::class.java)
        slaveFd = SLAVE_FD.invokeWithArguments(self) as Int
    }

    val columns get() = COLUMNS.invokeWithArguments(self) as Int
    val lines get() = LINES.invokeWithArguments(self) as Int

    fun setFont(font: QFont) {
        SET_FONT.invokeWithArguments(self, MemorySegment.ofAddress(QNativePointer.fromObject(font).pointer()))
    }

    fun send(text: String) {
        Arena.ofConfined().use { SEND_TEXT.invokeWithArguments(self, qstring(text, it)) }
    }

    fun text(): String {
        val buffer = QBuffer()
        buffer.open(QIODeviceBase.OpenModeFlag.WriteOnly)
        SAVE_HISTORY.invokeWithArguments(self, MemorySegment.ofAddress(QNativePointer.fromObject(buffer).pointer()))
        return String(buffer.data().toByteArray())
    }

    /** One of qtermwidget's own signals, which QtJambi knows only by Qt's meta object. */
    fun onSignal(signature: String, slot: () -> Unit) {
        val meta = widget.metaObject()
        val method = (0 until meta.methodCount()).map(meta::method)
            .first { it.methodSignature().toString() == signature }
        QMetaObject.connect(widget, method, QMetaObject.Slot0 { slot() })
    }

    companion object {
        private val library = SymbolLookup.libraryLookup("libqtermwidget6.so.2", Arena.global())
        private fun find(symbol: String, type: FunctionDescriptor): MethodHandle =
            Linker.nativeLinker().downcallHandle(library.find(symbol).orElseThrow(), type)
        private fun void(vararg taken: MemoryLayout) = FunctionDescriptor.ofVoid(*taken)

        private val CREATE = find("_ZNK11QTermWidget12createWidgetEi", FunctionDescriptor.of(ADDRESS, ADDRESS, JAVA_INT))
        private val SLAVE_FD = find("_ZNK11QTermWidget13getPtySlaveFdEv", FunctionDescriptor.of(JAVA_INT, ADDRESS))
        private val COLUMNS = find("_ZN11QTermWidget18screenColumnsCountEv", FunctionDescriptor.of(JAVA_INT, ADDRESS))
        private val LINES = find("_ZN11QTermWidget16screenLinesCountEv", FunctionDescriptor.of(JAVA_INT, ADDRESS))
        private val SET_FONT = find("_ZN11QTermWidget15setTerminalFontERK5QFont", void(ADDRESS, ADDRESS))
        private val SEND_TEXT = find("_ZN11QTermWidget8sendTextERK7QString", void(ADDRESS, ADDRESS))
        private val SAVE_HISTORY = find("_ZN11QTermWidget11saveHistoryEP9QIODevice", void(ADDRESS, ADDRESS))

        /** As `QString::fromRawData` makes one: no data of Qt's own, the text, its length. */
        private fun qstring(text: String, arena: Arena): MemorySegment {
            val made = arena.allocate(24, 8)
            made.set(ADDRESS, 8, arena.allocateFrom(text, Charsets.UTF_16LE))
            made.set(JAVA_LONG, 16, text.length.toLong())
            return made
        }
    }
}
