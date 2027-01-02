"""What the calls of /api/v1/media take: the library and Curotrack, videos, music and Sound's library care, Pineart. bodies.py says how
these are read. canon: 23. Spheres and the ecosystem"""

from pydantic import Field

from ..api_contract import Body, Number, NumberOrText, WholeOrText
from .bodies import Authors, Flag, Text, Texts, Whole

Year = WholeOrText | None


# ---------------------------------------------------------------- an entry: details, place, marks

class MediaDetailsBody(Body):
    title: Text = None
    authors: Authors = None
    year: Year = None
    series: Text = None
    volume: str | int | None = None
    publisher: Text = None
    isbn: Text = None
    summary: Text = None
    keywords: Texts = None
    genres: Texts = None
    started_on: Text = Field(None, description="YYYY, YYYY-MM or YYYY-MM-DD, empty for none")
    finished_on: Text = Field(None, description="YYYY, YYYY-MM or YYYY-MM-DD, empty for none")
    type: Text = Field(None, description="the entry's type, such as book or article-journal; a type set here is never moved by Library care's page rule")
    container_title: Text = Field(None, description="an article's journal")
    issue: Text = None
    pages: Text = Field(None, description="an article's page range, such as 123-145")
    doi: Text = None


Rating = NumberOrText | None


class MediaMarkBody(Body):
    status: Text = None
    rating: Rating = Field(None, description="the overall, in the library's own scale or written with its own: 8/10, 85%, 4½★; 0 takes it away")
    criteria: dict[str, Rating] | None = Field(None, description="criterion name to grade, written as rating is")
    automatic: bool | None = Field(None, description="true: the overall follows the criteria (or seasons) again instead of the one given by hand")
    progress: Whole = Field(None, ge=0, description="pages, chapters or episodes done, counted by hand")
    progress_total: Whole = Field(None, ge=0, description="how many there are")


class MediaSeasonBody(Body):
    """One season of a series or an anime; what is left out keeps its value (a new season gets the next number)."""

    kind: Text = Field(None, description="season (the default) or film: one of the show's films, with its own status and rating")
    number: Whole = None
    name: Text = Field(None, description="its own name, such as To the Top; empty reads Season N")
    episodes: Whole = Field(None, description="how many episodes it has")
    progress: Whole = Field(None, description="episodes watched")
    status: Text = None
    rating: Rating = Field(None, description="in the library's own scale; 0 takes it away")
    started_on: Text = Field(None, description="YYYY, YYYY-MM or YYYY-MM-DD, empty for none")
    finished_on: Text = Field(None, description="YYYY, YYYY-MM or YYYY-MM-DD, empty for none")
    year: Year = None


class MediaJoinBody(Body):
    uids: Texts = Field(None, description="the entries that become seasons of this show")


class MediaTrackingBody(MediaMarkBody):
    season: Whole = None
    started_on: Text = None
    finished_on: Text = None


class MediaFoundBody(Body):
    """A search or browse result as the API gave it, or at least a title."""

    title: Text = None
    type: Text = None
    provider: Text = None
    id: str | int | None = None
    authors: Authors = None
    year: Year = None
    publisher: Text = None
    isbn: Text = None
    url: Text = None
    summary: Text = None
    genres: Texts = None
    total: WholeOrText | None = None
    cover_url: Text = None
    subtitle: Text = None
    doi: Text = None
    container_title: Text = None
    volume: Text = None
    issue: Text = None
    pages: Text = None
    in_library: Text = None


class MediaNewBody(MediaFoundBody):
    status: Text = None
    stars: Number | None = Field(None, description="1 to 5")
    rating: Rating = Field(None, description="in the library's own scale, instead of stars")


class MangaChapterBody(Body):
    token: str
    folders: Texts = None


class MangaFolderBody(Body):
    chapters: list[MangaChapterBody]
    details: Text = Field(None, description="token of its details.json")
    cover: Text = Field(None, description="token of its cover")
    into: Text = Field(None, description="uid of the manga to add the chapters to")


class MediaAddBody(Body):
    chosen: MediaFoundBody | None = None
    kind: Text = None
    status: Text = None
    token: Text = Field(None, description="the file sent to /media/incoming before")
    folder: MangaFolderBody | None = None


class MediaPositionBody(Body):
    at: Text = Field(None, description="when it was read, now when left out; an older place than the stored one is not kept")
    fraction: Number | None = None
    cfi: Text = None


class MediaTimeBody(Body):
    seconds: Number | None = None
    day: Text = None


class HighlightBody(Body):
    section: Number | None = None
    quote: str
    note: Text = None
    cfi: Text = None
    color: Text = None
    uid: Text = Field(None, description="made by the phone, so sending twice makes one")


class HighlightChangeBody(Body):
    note: Text = None
    color: Text = None


class BookmarkBody(Body):
    section: Number | None = None
    fraction: Number | None = None
    cfi: Text = None
    label: Text = None
    uid: Text = Field(None, description="made by the phone, so sending twice makes one")


class VideoPlaceBody(Body):
    position: Number | None = Field(None, description="seconds")
    duration: Number | None = Field(None, description="seconds")
    watched: Flag = Field(None, description="instead of a place: marks the whole video")


# ---------------------------------------------------------------- Curotrack: collections, care, settings

class MediaRulesBody(Body):
    view: Text = None
    kinds: Texts = Field(None, description="book, comic, manga, article, anime, film, tv or game; any of them")
    genre: Text = None
    tag: Text = Field(None, description="a keyword or genre the entry has")
    score_from: WholeOrText | None = Field(None, description="rated at least this, 0 to 100 whatever the scale")
    status: Text = None
    author: Text = None
    year_from: Year = None
    year_to: Year = None
    order: Text = None
    limit: WholeOrText | None = None


class MediaCollectionBody(Body):
    name: Text = Field(None, description="a new collection needs one")
    description: Text = None
    icon: Text = None
    rules: MediaRulesBody | None = Field(None, description="makes one that fills itself; {} makes it hand-picked again")
    entries: Texts = Field(None, description="a hand-picked one's whole list, in order")
    part: Text = Field(None, description="only when it is made: read, finn or game for a player's own; none for Tracker's")


class WorksBody(Body):
    uids: Texts = None


class EntriesBody(Body):
    entries: Texts = None


class ReviewValuesBody(Body):
    """What the owner typed over a found detail before saying yes."""

    authors: Texts = None
    year: Text = None
    publisher: Text = None
    isbn: Text = None
    summary: Text = None
    genres: Texts = None


class ReviewPickBody(Body):
    uid: str
    fields: Texts = None
    values: ReviewValuesBody | None = None


class MergeDoublesBody(Body):
    keep: str
    others: Texts = None


class DoublesRuleBody(Body):
    kind: Flag = None
    author: Flag = None
    volume: Flag = None


class ArticlesRuleBody(Body):
    on: Flag = None
    pages: Whole = Field(None, ge=1, le=2000, description="a book shorter than this many pages counts as an article")


class MakeArticlesBody(Body):
    uids: list[str]
    kind: Text = Field(None, description="article-journal (the default) or book")


class OwnDetailsBody(Body):
    uids: Texts = None
    own: Flag = True


class ReviewPicksBody(Body):
    picks: list[ReviewPickBody] | None = None


class CareRunBody(Body):
    uids: Texts = Field(None, description="the entries to look up; left out: the whole library")


class CareSkipBody(Body):
    keys: Texts = None
    skip: Flag = True


class MergeAuthorsBody(Body):
    names: Texts = None
    into: str


class BooksBody(Body):
    books: Texts = None


class EditionsBody(Body):
    editions: Texts = None


class MediaSourceBody(Body):
    key: str
    on: bool


class MediaListPrefsBody(Body):
    hidden: Texts = None
    pinned: Texts = None
    order: Texts = None
    views: dict[str, str | None] | None = Field(None, description="collection (a kind, c:<uid> or * for every one): list, table or grid; null drops its own")
    orders: dict[str, str | None] | None = Field(None, description="collection: recent, added, title, author, year, rating, started, finished or manual")
    groups: dict[str, str | None] | None = Field(None, description="collection: status or off")
    columns: dict[str, list[str] | None] | None = Field(None, description="collection: the table's columns shown")


class MediaCriterionBody(Body):
    """A rating criterion: what is left out keeps its value."""

    name: Text = None
    weight: Number | None = Field(None, description="how heavy it is against the others, 0.1 to 10 (1 is even)")
    kinds: Texts = Field(None, description="the kinds it is graded for (book, manga, comic, film, tv, anime, game...); [] for every kind")


class MediaSettingsBody(Body):
    genres: Texts = Field(None, description="null goes back to the built-in list")
    scale: Text = None
    source: MediaSourceBody | None = None
    lists: MediaListPrefsBody | None = Field(None, description="Tracker's built-in collections, one per kind")
    one_entry_pages: bool | None = Field(None, description="whether a person with a single entry gets a page of their own")


# ---------------------------------------------------------------- music

Songs = list[str]  # uids


class MusicSwitchBody(Body):
    on: bool


class MusicGenresBody(Body):
    genres: list[str] | None = Field(description="null goes back to the built-in list")


class MusicPlayBody(Body):
    uid: str = Field(description="made by the device, so sending twice counts once")
    path: str
    at: Text = Field(None, description="when it was played, now when left out")
    day: Text = None
    seconds: Number | None = None


class MusicPlaysBody(Body):
    plays: list[MusicPlayBody] = Field(description="at most 1000")


class MusicFavouriteBody(Body):
    path: str
    on: Flag = None


class MusicRulesBody(Body):
    artist: Text = None
    genre: Text = None
    year_from: Year = None
    year_to: Year = None
    favourite: Flag = None
    min_plays: WholeOrText | None = None
    added_days: WholeOrText | None = None
    order: Text = Field(None, description="recently_added, most_played, title, year or random")
    limit: WholeOrText | None = None


class PlaylistBody(Body):
    name: Text = Field(None, description="a new playlist needs one")
    description: Text = None
    rules: MusicRulesBody | None = Field(None, description="makes one that fills itself")
    tracks: Texts = Field(None, description="the paths of its songs, in order")
    uid: Text = Field(None, description="only for a new one: made by the phone, so sending twice makes one")


class SongsBody(Body):
    ids: Songs


class SongsTrashBody(SongsBody):
    keep: str | None = Field(None, description="the song that takes over their plays and playlists")


class SongsOwnBody(SongsBody):
    own: Flag = None


class SongsMatchBody(Body):
    ids: Songs | None = Field(None, description="every loose song when left out")


class SongsReleaseBody(SongsBody):
    release: str = Field(description="a MusicBrainz release id")


class SongsLanguageBody(SongsBody):
    language: str


class SongsNamesBody(SongsBody):
    folder: str
    file: str


class MusicNamesBody(Body):
    from_: list[str] = Field(alias="from")
    to: Text = Field(None, description="empty takes the name off")


class MusicArtistNamesBody(MusicNamesBody):
    kind: str


class ArtistCountryBody(Body):
    name: str
    country: str


class SongSharedBody(Body):
    albumartist: Text = None
    album: Text = None
    date: str | int | None = None
    genre: Text = None
    discnumber: str | int | None = None
    releasecountry: Text = None
    language: Text = None


class SongTagsBody(SongSharedBody):
    title: Text = None
    artist: Text = None
    tracknumber: str | int | None = None


class SongBody(SongTagsBody):
    artists: Texts = None
    lyrics: Text = None
    cover: Text = Field(None, description="a picture in base64; empty takes it off")


class SongAddBody(Body):
    tags: SongTagsBody
    artists: Texts = None
    cover: Text = Field(None, description="a picture in base64")
    playlist: Text = None


class SongsChangeBody(SongsBody):
    changes: SongSharedBody
    artists: Texts = None
    cover: Text = Field(None, description="a picture in base64")


class LyricsBody(Body):
    text: Text = Field(None, description="empty takes the words off")


class AlbumsBody(Body):
    albums: list[list[str]] | None = Field(None, description="[artist, album] pairs; every album when left out")


class AlbumsOwnBody(Body):
    albums: list[list[str]] = Field(description="[artist, album] pairs")
    own: Flag = None


class SongMatchRowBody(Body):
    """A row as musicCareFindLoose gave it."""

    release: str
    title: str
    artist: Text = None
    artists: Texts = None
    albumartist: Text = None
    albumartist_id: Text = None
    album: Text = None
    tracknumber: str | int | None = None
    discnumber: str | int | None = None
    date: Text = None
    country: Text = None
    recording: Text = None
    group: Text = None


class SongMatchBody(Body):
    row: SongMatchRowBody


class SongsPutBackBody(Body):
    changes: list[int]


# ---------------------------------------------------------------- Pineart

class ArtItemBody(Body):
    title: Text = None
    description: Text = None
    source_url: Text = None
    variant_label: Text = None
    tags: Texts = None


class ArtBulkBody(Body):
    uids: Texts = None
    add: Texts = Field(None, description="keywords")
    remove: Texts = Field(None, description="keywords")
    board: Text = None
    delete: Flag = None


class ArtShownBody(Body):
    version: Text = None


class ArtCropBody(Body):
    box: list[Number]
    target: Text = Field(None, description="new, or version for another version of this one")
    board: Text = None
    width: Whole = None
    show: Flag = None


class ArtKeywordBody(Body):
    name: Text = None
    color: Text = None
    category: Text = None
    link_url: Text = None
    icon: Text = None
    sensitive: bool | int | None = Field(None, description="puts it in the NSFW collection, or takes it out")
    collections: Texts = Field(None, description="its own collections' uids, all of them")


class ArtMergeBody(Body):
    into: str


class ArtCategoryBody(Body):
    name: Text = None
    color: Text = None
    icon: Text = None
    links_enabled: bool | int | None = None
    collections: Texts = Field(None, description="the uids of every collection its keywords' pictures show in")


class ArtCollectionBody(Body):
    name: Text = Field(None, description="a new collection needs one")
    groups: Texts = Field(None, description="every group (category) whose keywords' pictures show in it")
    keywords: Texts = Field(None, description="every keyword of its own, besides its groups'")
    position: int | None = Field(None, description="where it goes in the list, from 0")


class ArtBoardBody(Body):
    name: Text = Field(None, description="a new board needs one")
    description: Text = None
    dynamic: bool | int | None = Field(None, description="only for a new one: a saved search")
    match_mode: Text = Field(None, description="any or all")
    cover: Text = None
    query: Texts = None
    sub_tags: Texts = None


class ArtBoardItemsBody(Body):
    add: Texts = None
    remove: Texts = None
    order: Texts = None


class ArtProfileBody(Body):
    display_name: Text = None
    description: Text = None
