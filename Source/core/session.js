/** session — dependencies: . */
ReaderApp.define("session", app => {
let libraryWindow, librarySelected, librarySelectionAnchor, librarySuppressClick, batchPolling, batchStarting, el, fields, book, active, editing, drag, zoom, pending, selectedCards, selectionAnchor, selectionKind, suppressCardClick, contextCard;

return {
get libraryWindow(){return libraryWindow;}, set libraryWindow(value){libraryWindow=value;},
get librarySelected(){return librarySelected;}, set librarySelected(value){librarySelected=value;},
get librarySelectionAnchor(){return librarySelectionAnchor;}, set librarySelectionAnchor(value){librarySelectionAnchor=value;},
get librarySuppressClick(){return librarySuppressClick;}, set librarySuppressClick(value){librarySuppressClick=value;},
get batchPolling(){return batchPolling;}, set batchPolling(value){batchPolling=value;},
get batchStarting(){return batchStarting;}, set batchStarting(value){batchStarting=value;},
get el(){return el;}, set el(value){el=value;},
get fields(){return fields;}, set fields(value){fields=value;},
get book(){return book;}, set book(value){book=value;},
get active(){return active;}, set active(value){active=value;},
get editing(){return editing;}, set editing(value){editing=value;},
get drag(){return drag;}, set drag(value){drag=value;},
get zoom(){return zoom;}, set zoom(value){zoom=value;},
get pending(){return pending;}, set pending(value){pending=value;},
get selectedCards(){return selectedCards;}, set selectedCards(value){selectedCards=value;},
get selectionAnchor(){return selectionAnchor;}, set selectionAnchor(value){selectionAnchor=value;},
get selectionKind(){return selectionKind;}, set selectionKind(value){selectionKind=value;},
get suppressCardClick(){return suppressCardClick;}, set suppressCardClick(value){suppressCardClick=value;},
get contextCard(){return contextCard;}, set contextCard(value){contextCard=value;},
initializeUI(){
libraryWindow = location.hash==='#library';
librarySelected = new Set();
librarySelectionAnchor = null;
librarySuppressClick = false;
batchPolling = false;
batchStarting = false;
el = id=>document.getElementById(id);
fields = ['original','reading','translation','note'];
},
initializeDocument(){
zoom = 'fit';
pending = Promise.resolve();
selectedCards = new Set();
selectionAnchor = null;
selectionKind = 'card';
suppressCardClick = false;
contextCard = null;
}
};
});
