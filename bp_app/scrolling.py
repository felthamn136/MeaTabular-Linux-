"""Mouse-wheel and focus scrolling for canvas-hosted forms."""


def bind_canvas_scrolling(canvas, content):
    def scroll_wheel(event):
        if canvas.yview() == (0.0, 1.0):
            return None
        if event.num == 4:
            direction = -1
        elif event.num == 5:
            direction = 1
        else:
            direction = -1 if event.delta > 0 else 1
        canvas.yview_scroll(direction, "units")
        return "break"

    def show_focused(event):
        widget = event.widget
        top = canvas.canvasy(0)
        widget_top = top + widget.winfo_rooty() - canvas.winfo_rooty()
        widget_bottom = widget_top + widget.winfo_height()
        if widget_top < top or widget_bottom > top + canvas.winfo_height():
            target = widget_top if widget_top < top else widget_bottom - canvas.winfo_height()
            bounds = canvas.bbox("all")
            if bounds and bounds[3] > 0:
                canvas.yview_moveto(target / bounds[3])

    def bind_widget(widget):
        for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            widget.bind(event, scroll_wheel, add="+")
        widget.bind("<FocusIn>", show_focused, add="+")
        for child in widget.winfo_children():
            bind_widget(child)

    for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        canvas.bind(event, scroll_wheel, add="+")
    bind_widget(content)
