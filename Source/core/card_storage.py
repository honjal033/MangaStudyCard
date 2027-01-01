"""Subtitle-style .mscd sidecars and remembered, removable file connections."""
import hashlib
import json
import os
import re
from datetime import datetime
import secrets
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from app.guards import require_editable_book
from core import card_schema, recovery
from features.cards.page_alignment import PageListChanged, rebind_images, remap_completed, update_proposals
from features.viewer.service import archive_entry, page_order


@dataclass(frozen=True)
class CardFile:
    source: Path
    target: Path
    member: str = ''

    @property
    def label(self):
        return f'{self.source} → {self.member}' if self.member else str(self.source)

    @property
    def key(self):
        base = os.path.normcase(os.path.abspath(self.source))
        # The archive path follows filesystem rules, the ZIP member is case-sensitive.
        return base + '!/' + self.member if self.member else base

    def exists(self):
        return bool(self.member) or self.source.is_file()

    def read_bytes(self):
        if not self.member:
            return self.source.read_bytes()
        try:
            with zipfile.ZipFile(self.source) as archive:
                return archive.read(self.member)
        except (zipfile.BadZipFile, KeyError, RuntimeError) as exc:
            raise ValueError('압축 안의 자막을 읽을 수 없습니다: ' + self.label) from exc


def subtitle_name(name):
    return name.lower().endswith('.mscd') and not name.startswith('._')


def subtitle_order(name, book_name):
    parts = PurePosixPath(name).parts
    return len(parts), parts[-1].casefold() != book_name.casefold(), name.casefold(), name


def folder_subtitle(source, preferred, image_extensions):
    matches = []
    for directory, subdirs, files in os.walk(source):
        base = Path(directory)
        # Folders with their own pages are separate volumes in the library.
        if base != source and any(Path(name).suffix.lower() in image_extensions for name in files):
            subdirs.clear()
            continue
        subdirs[:] = [name for name in subdirs if name != '__MACOSX']
        matches.extend((base / name).relative_to(source).as_posix() for name in files if subtitle_name(name))
        if base == source and matches:
            break
    if matches:
        return source / min(matches, key=lambda name: subtitle_order(name, preferred))


class SubtitleChoiceRequired(Exception):
    def __init__(self, details):
        self.details = details


def archive_subtitles(source, preferred):
    try:
        with zipfile.ZipFile(source) as archive:
            names = (name for name in archive.namelist()
                     if name.lower().endswith('.mscd') and archive_entry(name))
            return sorted(dict.fromkeys(names), key=lambda name: subtitle_order(name.replace('\\','/'), preferred))
    except zipfile.BadZipFile as exc:
        raise ValueError('만화 압축파일을 읽을 수 없습니다: ' + str(source)) from exc


def edit_copy_path(adjacent):
    if not adjacent.exists():
        return adjacent
    index = 1
    while True:
        label = f'편집본 {index}'
        path = adjacent.with_name(f'{adjacent.stem} ({label}).mscd')
        if not path.exists():
            return path
        index += 1


def edit_copies(adjacent):
    pattern = re.compile(re.escape(adjacent.stem)+r' \(편집본(?: ([1-9][0-9]{0,8}))?\)\.mscd',re.I)
    found = []
    with os.scandir(adjacent.parent) as entries:
        for entry in entries:
            match = pattern.fullmatch(entry.name)
            if match and entry.is_file(follow_symlinks=False):
                found.append((int(match[1] or 0),Path(entry.path)))
    return [path for _,path in sorted(found)]


def choice_details(token,item):
    details=dict(token=token,inside=bool(item.member),name=item.member or item.source.name)
    try:
        if item.member:
            with zipfile.ZipFile(item.source) as archive:
                info=archive.getinfo(item.member)
                date=datetime(*info.date_time)
                raw=archive.read(info)
        else:
            date=datetime.fromtimestamp(item.source.stat().st_mtime)
            raw=item.read_bytes()
        data=json.loads(raw.decode('utf-8-sig'))
        details.update(modified=date.strftime('%Y-%m-%d %H:%M'),
                       count=sum(len(page['cards']) for page in data['pages']),
                       pair=data.get('source_language','ja')+' → '+data.get('target_language','ko'))
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,zipfile.BadZipFile):
        details.update(error='자막 정보 확인 불가')
    return details


class CardStorage:
    def __init__(self, reader): self.r=reader
    def initialize(self, conn):
        conn.execute('create table if not exists study_card_links(book text primary key,path text not null)')
        conn.execute('create table if not exists study_card_edit_copies(book text primary key,path text not null)')
        conn.execute('create table if not exists study_card_choices(book text primary key,token text not null)')
        conn.execute('create trigger if not exists study_card_choice_removed after delete on books begin delete from study_card_choices where book=old.id; end')
        conn.execute('create table if not exists study_card_sync(book text primary key,path text not null,digest text not null)')
        conn.execute('create trigger if not exists study_card_removed after delete on books begin delete from study_card_links where book=old.id; delete from study_card_sync where book=old.id; end')
        conn.execute('create trigger if not exists study_card_copy_removed after delete on books begin delete from study_card_edit_copies where book=old.id; end')
    def book_source(self, conn, book):
        row=conn.execute('select source from books where id=?',(book,)).fetchone()
        if row is None:raise ValueError('목록에서 작품을 찾을 수 없습니다.')
        return Path(row[0])
    def automatic_file(self, conn, book, linked=None):
        source = self.book_source(conn, book)
        archives = {'.zip', '.cbz', '.epub'}
        if linked and (source.is_dir() or source.suffix.lower() not in archives):
            return CardFile(linked, linked)
        if source.is_dir() or source.suffix.lower() not in self.r.EXT | archives:
            filename = source.name + '.mscd'
            inside = folder_subtitle(source, filename, self.r.EXT)
            if inside:
                return CardFile(inside, inside)
            # Sort new subtitles before numbered pages. External subtitles still match the folder name.
            target = source / ('_' + filename)
            adjacent = source.with_name(filename)
            return CardFile(adjacent if adjacent.is_file() else target, target)
        adjacent = source.with_suffix('.mscd')
        if source.suffix.lower() in archives and source.is_file():
            members = archive_subtitles(source, adjacent.name)
            copies = edit_copies(adjacent)
            if members or copies or getattr(self.r.subtitle_request,'choice',''):
                target = edit_copy_path(adjacent)
                files = [CardFile(source, target, member) for member in members]
                if adjacent.is_file():
                    files.append(CardFile(adjacent, adjacent))
                files.extend(CardFile(path,path) for path in copies)
                if len(files)>1 or getattr(self.r.subtitle_request,'choice',''):
                    chosen = self.choose_archive_file(conn,book,source,files)
                    if linked and chosen.source != linked:
                        conn.execute('delete from study_card_links where book=?',(book,))
                        conn.execute('delete from study_card_edit_copies where book=?',(book,))
                    return chosen
                return CardFile(linked, linked) if linked else files[0]
        return CardFile(linked or adjacent, linked or adjacent)
    def choose_archive_file(self, conn, book, source, files):
        # Bind the choice to the complete candidate list. Never accept a client path.
        group = hashlib.sha256(json.dumps([book, [f.key for f in files]]).encode()).hexdigest()
        options = {f'{group}-{index}':item for index,item in enumerate(files)}
        selected = getattr(self.r.subtitle_request,'choice','')
        saved = conn.execute('select token from study_card_choices where book=?',(book,)).fetchone()
        if selected in options:
            if not saved or saved[0]!=selected:
                conn.execute('insert or replace into study_card_choices values(?,?)',(book,selected))
            return options[selected]
        if not getattr(self.r.subtitle_request,'opening',False) and not selected and saved and saved[0] in options:
            return options[saved[0]]
        if not hasattr(self.r.subtitle_request,'choice'):
            raise ValueError('자막이 여러 개입니다. 작품을 열어 사용할 자막을 먼저 선택해 주세요.')
        raise SubtitleChoiceRequired(dict(book=source.name,stale=bool(selected),files=[
            choice_details(token,item) for token,item in options.items()]))
    def linked_path(self, conn, book):
        self.initialize(conn)
        row=conn.execute('select path from study_card_links where book=?',(book,)).fetchone()
        return Path(row[0]) if row else None
    def edit_copy(self, conn, book):
        row=conn.execute('select path from study_card_edit_copies where book=?',(book,)).fetchone()
        if row and Path(row[0]).is_file():
            return Path(row[0])
    def location(self, conn, book):
        linked = self.linked_path(conn, book) or self.edit_copy(conn, book)
        opening = getattr(self.r.subtitle_request,'opening',False)
        if linked and not opening:
            return CardFile(linked, linked)
        location = self.automatic_file(conn, book, linked)
        # Preparation and view loading can both resolve the file in one request.
        if opening:
            self.r.subtitle_request.opening = False
        return location
    def path(self, conn, book):
        return self.location(conn, book).target
    def legacy(self, book):
        return list(self.r.EXPORT.glob('*[-_]'+book[:12]+'.mscd'))
    @staticmethod
    def read(path):
        raw=path.read_bytes()
        return json.loads(raw.decode('utf-8-sig')),hashlib.sha256(raw).hexdigest()
    def record(self, conn, book, location, digest):
        self.initialize(conn)
        conn.execute('insert or replace into study_card_sync values(?,?,?)',(book,location.key,digest))
    def collision(self, conn, book, location):
        manual=conn.execute('select 1 from study_card_links where book=?',(book,)).fetchone()
        other=conn.execute('select book from study_card_sync where path=? and book!=?',(location.key,book)).fetchone()
        if other and not manual:
            raise ValueError('같은 이름의 카드 파일을 다른 작품에서 사용 중입니다. 카드 파일 열기로 사용할 파일을 직접 연결해 주세요.')
    def load(self, conn, book, force=False, location=None, updated_refs=None, *, persist_upgrade=True):
        location = location or self.location(conn, book)
        if not location.exists():
            if updated_refs is not None:
                raise PageListChanged()
            if conn.execute('select 1 from study_card_links where book=?',(book,)).fetchone():
                raise ValueError('연결한 카드 파일을 찾을 수 없습니다: '+location.label)
            return False
        self.collision(conn,book,location)
        original,digest=self.read(location)
        approval = getattr(self.r.subtitle_request, 'approval', None)
        if persist_upgrade and approval is not None and card_schema.pending(original):
            # Approval only covers this exact source, revision, destination and format.
            identity = [book, location.key, digest, str(location.target), card_schema.current()]
            token = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
            if approval != token:
                source = self.book_source(conn, book)
                raise card_schema.ConfirmationRequired(dict(
                    book=source.name, file=location.member or location.source.name,
                    target=str(location.target), version=original['schema_version'],
                    latest=card_schema.current(), token=token))
        payload = card_schema.upgrade(original)
        migrating = payload is not original
        old=conn.execute('select path,digest from study_card_sync where book=?',(book,)).fetchone()
        if not migrating and updated_refs is None and not force and old==(location.key,digest):
            self.r._language_module.load_metadata(conn,book,payload,only_missing=True)
            return False
        if not migrating or not persist_upgrade:
            self._load_document(conn, book, location, payload, old, updated_refs)
            self.record(conn,book,location,digest)
            return True

        # A reader may catch a file error and commit the rest of its transaction.
        # In that case undo the import as well as any page or language changes.
        if not conn.in_transaction:
            conn.execute('begin immediate')
        conn.execute('savepoint upgrade_subtitle')
        try:
            self._load_document(conn, book, location, payload, old, updated_refs)
            raw = location.read_bytes()
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError('변환 중 자막 파일이 변경되어 덮어쓰지 않았습니다. 작품을 다시 열어 주세요.')
            # Preserve extension fields by saving the converted document itself.
            self.save(conn, book, location, location.target, raw, payload, original, False)
        except Exception:
            conn.execute('rollback to upgrade_subtitle')
            raise
        finally:
            conn.execute('release upgrade_subtitle')
        return True
    def _load_document(self, conn, book, location, payload, old, updated_refs):
        registered = json.loads(conn.execute('select refs from books where id=?', (book,)).fetchone()[0])
        same_book = isinstance(payload,dict) and payload.get('book_id') == book
        # Portable works may retain a different book ID. An established connection and
        # a shared stable card ID identify the previously imported subtitle in that case.
        if not same_book and old and old[0] == location.key and isinstance(payload,dict) and payload.get('images') != registered:
            ids = {c['id'] for p in payload.get('pages',[]) if isinstance(p,dict)
                   for c in p.get('cards',[]) if isinstance(c,dict) and isinstance(c.get('id'),str)}
            same_book = bool(ids) and any(c.get('id') in ids for body, in conn.execute(
                'select body from cards where book=?', (book,)) for c in json.loads(body))
        if same_book and payload.get('images') != registered:
            source = self.book_source(conn,book)
            actual = self.r.pages(source) if updated_refs is None else updated_refs
            # A split page such as 01201 can follow 012 even when a numeric sort puts it last.
            actual = page_order(source, actual, payload.get('images'))
            if updated_refs is not None or actual != registered:
                updated_refs = actual
        if updated_refs is None:
            self.r.import_study_card(conn,payload,current_book=book)
        else:
            if not same_book or not updated_refs or payload.get('images') != updated_refs:
                raise PageListChanged()
            # Some callers turn import errors into UI warnings. Roll back the rebind as one unit.
            if not conn.in_transaction:
                conn.execute('begin immediate')
            conn.execute('savepoint corrected_pages')
            try:
                # First preparation runs before a job can start, sometimes inside its lock.
                if book not in self.r._preparing_books:
                    require_editable_book(self.r, book)
                targets = rebind_images(conn, book, registered, updated_refs)
                remap_completed(conn, book, targets)
                self.r.import_study_card(conn, payload, current_book=book)
                card_pages = {c['id']:p['page']-1 for p in payload['pages'] for c in p['cards']}
                update_proposals(conn, book, card_pages)
            except Exception:
                conn.execute('rollback to corrected_pages')
                raise
            finally:
                conn.execute('release corrected_pages')
        self.r.initialize_library_summaries(conn)
        translated=sum(bool(c.get('translation')) for p in payload['pages'] for c in p['cards'])
        conn.execute('insert or replace into library_summaries values(?,?)',(book,translated))
    def stage_layout_source(self, conn, book):
        """Stage a first import for preview or explicit layout save within the caller's transaction."""
        location = self.location(conn,book)
        self.collision(conn,book,location)
        payload,digest = self.read(location)
        payload = card_schema.upgrade(payload)
        if (not isinstance(payload,dict) or payload.get('book_id') != book
                or conn.execute('select 1 from study_card_sync where book=?',(book,)).fetchone()
                or conn.execute('select 1 from cards where book=?',(book,)).fetchone()):
            raise ValueError('작품과 자막을 안전하게 연결할 수 없습니다. ' + location.label +
                             ' 파일을 확인하고 이 작품에 맞는 자막으로 교체한 뒤 다시 확인해 주세요.')
        self.r.import_study_card(conn,payload,current_book=book,layout_source=True)
        self.record(conn,book,location,digest)
        return payload['images']
    def check_write(self, conn, book, location):
        self.initialize(conn);self.collision(conn,book,location)
        old=conn.execute('select path,digest from study_card_sync where book=?',(book,)).fetchone()
        raw = location.read_bytes() if location.exists() else None
        if raw is not None and (not old or old[0]!=location.key or hashlib.sha256(raw).hexdigest()!=old[1]):
            raise ValueError('카드 파일이 외부에서 변경되었습니다. 덮어쓰지 않았습니다. 현재 편집을 다른 이름으로 저장하거나 작품을 다시 열어 주세요.')
        return raw
    def save(self, conn, book, location, target, raw, data, previous_data, save_as):
        output = CardFile(target, target)
        if not save_as:
            self.collision(conn, book, output)
        new_file = raw is None or output.key != location.key
        if new_file or data != previous_data:
            previous_raw = raw
            raw = json.dumps(data, ensure_ascii=False, indent=2).encode('utf-8')
            temp = target.with_suffix('.' + secrets.token_hex(6) + '.tmp')
            try:
                temp.write_bytes(raw)
                if new_file and not save_as:
                    # Publish a new copy without overwriting a sidecar created during the save.
                    if os.name == 'nt':
                        temp.rename(target)
                    else:
                        os.link(temp, target)
                else:
                    if not new_file and previous_raw is not None and raw != previous_raw:
                        recovery.maintain(self.r,conn,book,previous_raw)
                        if target.read_bytes()!=previous_raw:
                            raise ValueError('복구본을 만드는 동안 자막이 외부에서 변경되어 저장을 중단했습니다.')
                    temp.replace(target)
            finally:
                temp.unlink(missing_ok=True)
        self.record(conn, book, output, hashlib.sha256(raw).hexdigest())
        if save_as:
            conn.execute('insert or replace into study_card_links values(?,?)',(book,str(target)))
        elif location.member:
            # Reopen this copy while it exists, until the user restores automatic discovery.
            conn.execute('insert or replace into study_card_edit_copies values(?,?)',(book,str(target)))
    def info(self, conn, book):
        linked = self.linked_path(conn, book)
        copy = None if linked else self.edit_copy(conn, book)
        active = linked or copy
        if active:
            location = CardFile(active, active)
            source = self.book_source(conn, book)
            automatic = source / (source.name + '.mscd') if source.is_dir() else source.with_suffix('.mscd')
        else:
            location = self.automatic_file(conn, book)
            automatic = location.target
        chosen=conn.execute('select 1 from study_card_choices where book=?',(book,)).fetchone()
        return dict(path=location.label, automatic=str(automatic), save_path=str(location.target),chosen=bool(chosen),
                    manual=bool(linked), edit_copy=bool(copy), exists=location.exists())
    def link(self, conn, book, path):
        path=Path(path).resolve()
        if path.suffix.lower()!='.mscd' or not path.is_file():raise ValueError('.mscd 카드 파일을 선택해 주세요.')
        self.initialize(conn)
        conn.execute('insert or replace into study_card_links values(?,?)',(book,str(path)))
        self.load(conn,book,force=True)
        return self.info(conn,book)
    def automatic(self, conn, book):
        self.initialize(conn)
        conn.execute('delete from study_card_links where book=?',(book,))
        conn.execute('delete from study_card_edit_copies where book=?',(book,))
        conn.execute('delete from study_card_choices where book=?',(book,))
        conn.execute('delete from study_card_sync where book=?',(book,))
        if not self.load(conn,book,force=True):
            refs=json.loads(conn.execute('select refs from books where id=?',(book,)).fetchone()[0])
            self.r.import_study_card(conn,dict(schema_version=card_schema.current(),images=refs,pages=[],balloon_display=dict(version=1,mode='all',custom_base=True,has_custom=False,cards={},card_styles={},directions={},opacities={})),current_book=book)
        return self.info(conn,book)
