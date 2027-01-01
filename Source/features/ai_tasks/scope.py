"""Convert the inclusive page numbers shown in the work dialog to image indices."""
def page_range(args, page_count):
    first, last = args.get('first_page'), args.get('last_page')
    if type(first) is not int or type(last) is not int or not 1 <= first <= last <= page_count:
        raise ValueError(f'시작·끝 쪽을 1~{page_count}쪽 안에서 순서대로 입력해 주세요.')
    return range(first - 1, last)
